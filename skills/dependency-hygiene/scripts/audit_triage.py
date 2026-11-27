#!/usr/bin/env python3
"""Triage pip-audit JSON output: group vulnerabilities by package and suggest upgrades.

Input: the JSON written by `pip-audit -f json` (object with "dependencies", pip-audit 2.x,
or the older top-level list). For each vulnerable package it prints the installed
version, the advisory ids with aliases (CVE/GHSA), the smallest version that fixes every
advisory, and the upgrade command. Advisories with no fix are listed separately, and
packages pip-audit skipped (not on PyPI, editable installs) are reported.

Accepted risks go in an ignore file: one advisory id or alias per line, then an optional
"# reason". Ignores without a reason are reported.
Read-only, offline. Exit codes: 0 = nothing unignored, 1 = vulnerabilities remain, 2 = error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


def vkey(v: str) -> tuple:
    nums = [int(x) for x in re.findall(r"\d+", v.split("+", maxsplit=1)[0])[:6]]
    pre = 0 if re.search(r"(a|b|rc|dev)\d*$", v) else 1
    return (tuple(nums + [0] * (6 - len(nums))), pre)


def load_ignores(path: Path | None, extra: list[str]) -> tuple[dict[str, str], list[str]]:
    ignores = {i.strip().upper(): "" for i in extra}
    problems: list[str] = []
    if path is not None:
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            ident, _, reason = line.partition("#")
            ident = ident.strip().upper()
            ignores[ident] = reason.strip()
            if not reason.strip():
                problems.append(f"{path}:{n}: ignore for {ident} has no reason")
    return ignores, problems


def triage(data: object, ignores: dict[str, str]) -> dict:
    deps = data.get("dependencies", []) if isinstance(data, dict) else data
    if not isinstance(deps, list):
        raise ValueError("not pip-audit JSON: expected a 'dependencies' list")
    packages, no_fix, skipped, ignored = [], [], [], []
    total = 0
    for dep in deps:
        if not isinstance(dep, dict) or "name" not in dep:
            raise ValueError("not pip-audit JSON: dependency entries need 'name'")
        if dep.get("skip_reason"):
            skipped.append({"name": dep["name"], "reason": dep["skip_reason"]})
            continue
        vulns = []
        for v in dep.get("vulns", []) or []:
            ids = {str(v.get("id", "")).upper(), *(str(a).upper() for a in v.get("aliases", []) or [])}
            hit = next((i for i in ids if i in ignores), None)
            if hit:
                ignored.append({"name": dep["name"], "id": v.get("id"), "reason": ignores[hit]})
                continue
            vulns.append(v)
        if not vulns:
            continue
        total += len(vulns)
        current = str(dep.get("version", ""))
        fix_candidates = []
        unfixed = []
        for v in vulns:
            fixes = [f for f in v.get("fix_versions", []) or [] if vkey(f) > vkey(current)]
            if fixes:
                fix_candidates.append(min(fixes, key=vkey))
            else:
                unfixed.append(v.get("id"))
        target = max(fix_candidates, key=vkey) if fix_candidates else None
        entry = {
            "name": dep["name"],
            "version": current,
            "advisories": [
                {
                    "id": v.get("id"),
                    "aliases": v.get("aliases", []),
                    "fix_versions": v.get("fix_versions", []),
                    "summary": (v.get("description") or "").strip().splitlines()[0][:160]
                    if v.get("description")
                    else "",
                }
                for v in vulns
            ],
            "fix_version": target,
            "unfixed": unfixed,
            "major_upgrade": bool(target and vkey(target)[0][0] > vkey(current)[0][0]),
        }
        packages.append(entry)
        if unfixed:
            no_fix.append({"name": dep["name"], "ids": unfixed})
    packages.sort(key=lambda p: (-len(p["advisories"]), p["name"].lower()))
    return {
        "vulnerable_packages": len(packages),
        "vulnerabilities": total,
        "packages": packages,
        "no_fix": no_fix,
        "skipped": skipped,
        "ignored": ignored,
    }


def render(r: dict) -> str:
    lines = [f"pip-audit triage: {r['vulnerabilities']} vulnerabilities in {r['vulnerable_packages']} packages"]
    for p in r["packages"]:
        ids = ", ".join(
            a["id"] + (f" ({', '.join(x for x in a['aliases'] if x.startswith('CVE'))})" if a["aliases"] else "")
            for a in p["advisories"]
        )
        lines.append(f"\n{p['name']} {p['version']}: {ids}")
        if p["fix_version"]:
            warn = "  [major version upgrade: read the changelog]" if p["major_upgrade"] else ""
            lines.append(f"  upgrade to >= {p['fix_version']}{warn}")
            lines.append(f'  pip install "{p["name"]}>={p["fix_version"]}"   |   uv lock --upgrade-package {p["name"]}')
        if p["unfixed"]:
            lines.append(f"  no fixed release for: {', '.join(p['unfixed'])} -> mitigate, pin away or replace")
    if r["skipped"]:
        lines.append("\nNot audited: " + ", ".join(f"{s['name']} ({s['reason']})" for s in r["skipped"]))
    if r["ignored"]:
        lines.append("Ignored: " + ", ".join(f"{i['name']} {i['id']}" for i in r["ignored"]))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("report", help="pip-audit JSON file (pip-audit -f json -o audit.json), or - for stdin")
    p.add_argument("--ignore", action="append", default=[], metavar="ID", help="advisory id or alias to accept")
    p.add_argument("--ignore-file", type=Path, help="file with one id per line and '# reason'")
    p.add_argument("--json", action="store_true", help="print JSON")
    args = p.parse_args(argv)
    try:
        text = sys.stdin.read() if args.report == "-" else Path(args.report).read_text(encoding="utf-8")
        data = json.loads(text)
        ignores, problems = load_ignores(args.ignore_file, args.ignore)
        result = triage(data, ignores)
    except (OSError, ValueError) as exc:  # JSONDecodeError is a ValueError
        print(f"error: {exc}", file=sys.stderr)
        return 2
    result["ignore_problems"] = problems
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(render(result))
        for prob in problems:
            print(f"warning: {prob}", file=sys.stderr)
    return 1 if result["vulnerabilities"] else 0


if __name__ == "__main__":
    sys.exit(main())
