#!/usr/bin/env python3
"""Check Python dependency declarations for unpinned, duplicate and conflicting requirements.

Reads requirements*.txt (following -r/-c includes), pyproject.toml ([project]
dependencies, optional-dependencies, [dependency-groups]) and uv.lock. Reports:
  * unpinned requirements (rules differ for applications and libraries)
  * exact pins and missing lower bounds in library metadata
  * duplicates of the same normalized name in one file or group
  * conflicting specifiers across files (==1.0 vs >=2, lower bound above upper bound)
  * VCS/URL requirements without a commit or hash
  * credentials embedded in --index-url (value never printed)
  * partial --hash usage (pip hash-checking mode then fails)
  * uv.lock out of date with pyproject.toml (missing package, locked version outside range)

pyproject.toml and uv.lock need Python 3.11+ (tomllib) or tomli; requirements files work
on any Python 3.8+. Read-only, offline. Exit codes: 0 ok, 1 findings at or above
--fail-on, 2 error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

try:
    import tomllib as _toml
except ModuleNotFoundError:  # pragma: no cover - depends on interpreter
    try:
        import tomli as _toml  # type: ignore[no-redef]
    except ModuleNotFoundError:
        _toml = None

SEVERITIES = ["info", "low", "medium", "high"]
REQ_RE = re.compile(r"^\s*(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[(?P<extras>[^\]]*)\])?\s*(?P<rest>.*)$")
SPEC_RE = re.compile(r"(===|==|!=|~=|>=|<=|>|<)\s*([A-Za-z0-9.*+!_-]+)")
VER_RE = re.compile(
    r"^v?(?:(\d+)!)?(\d+(?:\.\d+)*)(?:[-_.]?(a|b|c|rc|alpha|beta|pre|preview)[-_.]?(\d*))?"
    r"(?:[-_.]?(post|rev|r)[-_.]?(\d*))?(?:[-_.]?(dev)[-_.]?(\d*))?",
    re.I,
)
CRED_RE = re.compile(r"://[^/\s:@]+:[^/\s@]+@|://[^/\s:@]{16,}@")


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


class Req:
    def __init__(self, raw: str, source: str, line: int, kind: str, group: str) -> None:
        self.raw = raw.strip()
        self.source = source
        self.line = line
        self.kind = kind  # "app" or "lib"
        self.group = group
        body, _, marker = self.raw.partition(";")
        self.marker = marker.strip()
        self.url = ""
        if " @ " in body or body.strip().startswith(("git+", "http://", "https://", "file:", "-e")):
            name_part, _, url = body.partition("@") if " @ " in body else ("", "", body)
            self.url = url.strip()
            body = name_part
        m = REQ_RE.match(body) if body.strip() else None
        self.name = normalize(m.group("name")) if m else _name_from_url(self.url)
        rest = m.group("rest") if m else ""
        self.specs = [(op, v) for op, v in SPEC_RE.findall(rest)]

    @property
    def where(self) -> str:
        return f"{self.source}:{self.line}" if self.line else self.source


def _name_from_url(url: str) -> str:
    m = re.search(r"#egg=([A-Za-z0-9._-]+)", url)
    if m:
        return normalize(m.group(1))
    tail = url.rstrip("/").rsplit("/", 1)[-1]
    tail = re.sub(r"\.git(@.*)?$", "", tail)
    return normalize(re.split(r"[-_]\d", tail)[0]) if tail else ""


def vkey(v: str) -> tuple:
    m = VER_RE.match(v.strip())
    if not m:
        return ((0,) * 6, 0, 0, 0)
    release = tuple(int(x) for x in m.group(2).split("."))
    release = release + (0,) * (6 - len(release))
    pre_rank = {"a": 0, "alpha": 0, "b": 1, "beta": 1, "c": 2, "rc": 2, "pre": 2, "preview": 2}
    if m.group(7):  # dev release sorts before everything else of that release
        rank = -1
    elif m.group(3):
        rank = pre_rank[m.group(3).lower()]
    else:
        rank = 3
    pre_n = int(m.group(4) or 0)
    post = int(m.group(6) or 0) + 1 if m.group(5) else 0
    return (release[:6], rank, pre_n, post)


def satisfies(version: str, op: str, spec: str) -> bool:
    if op == "===":
        return version == spec
    if spec.endswith(".*") and op in ("==", "!="):
        prefix = vkey(spec[:-2])[0]
        n = len(spec[:-2].split("."))
        match = vkey(version)[0][:n] == prefix[:n]
        return match if op == "==" else not match
    a, b = vkey(version), vkey(spec)
    if op == "==":
        return a == b
    if op == "!=":
        return a != b
    if op == ">=":
        return a >= b
    if op == "<=":
        return a <= b
    if op == ">":
        return a > b
    if op == "<":
        return a < b
    if op == "~=":
        parts = spec.split(".")
        if len(parts) < 2:
            return a >= b
        upper = [int(re.match(r"\d+", p).group()) for p in parts[:-1]]
        upper[-1] += 1
        return a >= b and a[0] < tuple(upper + [0] * (6 - len(upper)))
    return True


def _bounds(specs: list[tuple[str, str]]) -> tuple[str | None, str | None]:
    lower = upper = None
    for op, v in specs:
        if op in (">=", ">", "~="):
            if lower is None or vkey(v) > vkey(lower):
                lower = v
        if op in ("<", "<="):
            if upper is None or vkey(v) < vkey(upper):
                upper = v
        if op == "~=" and len(v.split(".")) >= 2:
            nums = [int(re.match(r"\d+", p).group()) for p in v.split(".")[:-1]]
            nums[-1] += 1
            cap = ".".join(map(str, nums))
            if upper is None or vkey(cap) < vkey(upper):
                upper = cap
    return lower, upper


# ---------------------------------------------------------------- readers


def read_requirements(path: Path, findings: list[dict], seen: set | None = None) -> list[Req]:
    seen = seen if seen is not None else set()
    resolved = path.resolve()
    if resolved in seen:
        return []
    seen.add(resolved)
    reqs: list[Req] = []
    text = path.read_text(encoding="utf-8")
    logical: list[tuple[int, str]] = []
    buf, start = "", 0
    for i, line in enumerate(text.splitlines(), 1):
        if not buf:
            start = i
        if line.rstrip().endswith("\\"):
            buf += line.rstrip()[:-1] + " "
            continue
        logical.append((start, buf + line))
        buf = ""
    hashed, total = 0, 0
    for lineno, line in logical:
        line = re.sub(r"(^|\s)#.*$", "", line).strip()
        if not line:
            continue
        if CRED_RE.search(line) and line.startswith(("-i", "--index-url", "--extra-index-url", "-f", "--find-links")):
            findings.append(
                _f(
                    "high",
                    "index.credentials",
                    "",
                    f"{path}:{lineno}",
                    "credentials embedded in an index URL (value hidden)",
                    "rotate the credential; use PIP_INDEX_URL or keyring instead of committing it",
                )
            )
            continue
        m = re.match(r"^(-r|--requirement|-c|--constraint)\s*=?\s*(\S+)", line)
        if m:
            inc = (path.parent / m.group(2)).resolve()
            if inc.exists():
                kind = "constraint" if m.group(1) in ("-c", "--constraint") else "req"
                sub = read_requirements(inc, findings, seen)
                for r in sub:
                    if kind == "constraint":
                        r.group = "constraints"
                reqs += sub
            else:
                findings.append(
                    _f("medium", "include.missing", "", f"{path}:{lineno}", f"included file {m.group(2)} not found", "")
                )
            continue
        if line.startswith("-") and not line.startswith(("-e", "--editable")):
            continue  # other pip options (--index-url without credentials, --pre, ...)
        if line.startswith(("-e", "--editable")):
            line = re.sub(r"^(-e|--editable)\s*=?\s*", "", line)
            if line.startswith((".", "/")):
                continue  # local editable project, nothing to pin
        has_hash = "--hash" in line
        line = re.sub(r"\s--hash[=\s]\S+", "", line).strip()
        total += 1
        hashed += has_hash
        reqs.append(Req(line, str(path), lineno, "input" if path.suffix == ".in" else "app", path.name))
    if 0 < hashed < total:
        findings.append(
            _f(
                "medium",
                "hashes.partial",
                "",
                str(path),
                f"{hashed} of {total} requirements have --hash; pip's hash-checking mode rejects the rest",
                "regenerate with pip-compile --generate-hashes or uv pip compile --generate-hashes",
            )
        )
    return reqs


def _need_toml() -> None:
    if _toml is None:
        raise RuntimeError("reading TOML needs Python 3.11+ (tomllib) or 'pip install tomli'")


def read_pyproject(path: Path, kind: str) -> tuple[list[Req], str]:
    _need_toml()
    with path.open("rb") as fh:
        data = _toml.load(fh)
    project = data.get("project", {}) if isinstance(data.get("project"), dict) else {}
    reqs: list[Req] = []
    for dep in project.get("dependencies", []) or []:
        if isinstance(dep, str):
            reqs.append(Req(dep, str(path), 0, kind, "project.dependencies"))
    for extra, deps in (project.get("optional-dependencies") or {}).items():
        for dep in deps or []:
            if isinstance(dep, str):
                reqs.append(Req(dep, str(path), 0, kind, f"optional-dependencies.{extra}"))
    for group, deps in (data.get("dependency-groups") or {}).items():
        for dep in deps or []:
            if isinstance(dep, str):  # {include-group = "..."} tables are skipped
                reqs.append(Req(dep, str(path), 0, "group", f"dependency-groups.{group}"))
    return reqs, normalize(project.get("name", "")) if project.get("name") else ""


def read_uv_lock(path: Path) -> dict[str, list[str]]:
    _need_toml()
    with path.open("rb") as fh:
        data = _toml.load(fh)
    locked: dict[str, list[str]] = {}
    for pkg in data.get("package", []) or []:
        if isinstance(pkg, dict) and pkg.get("name"):
            locked.setdefault(normalize(pkg["name"]), []).append(str(pkg.get("version", "")))
    return locked


# ---------------------------------------------------------------- checks


def _f(severity: str, check: str, package: str, where: str, message: str, fix: str) -> dict:
    return {"severity": severity, "check": check, "package": package, "where": where, "message": message, "fix": fix}


def check(reqs: list[Req], locked: dict[str, list[str]] | None = None, project_name: str = "") -> list[dict]:
    out: list[dict] = []
    for r in reqs:
        if not r.name:
            continue
        if r.url:
            if r.url.startswith("git+") or "+git" in r.url[:12]:
                if not re.search(r"@[0-9a-f]{40}\b", r.url):
                    out.append(
                        _f(
                            "medium",
                            "vcs.unpinned",
                            r.name,
                            r.where,
                            "VCS requirement without a full commit hash; a branch or tag can move",
                            "pin to @<40-char commit sha>, or publish a release",
                        )
                    )
            elif r.url.startswith(("http://", "https://")) and "#sha256=" not in r.url:
                out.append(_f("low", "url.no_hash", r.name, r.where, "URL requirement without #sha256=", "add a hash"))
            continue
        ops = {op for op, _ in r.specs}
        if r.group == "constraints":
            continue
        if r.kind == "input":
            continue  # requirements.in: ranges are intended, the compiled .txt is checked
        if r.kind == "group":
            if not r.specs:
                out.append(
                    _f(
                        "info",
                        "no_lower_bound",
                        r.name,
                        r.where,
                        f"dev dependency '{r.raw}' has no lower bound",
                        "fine with a lock file; otherwise add >=",
                    )
                )
            continue
        if r.kind == "app":
            if not r.specs:
                out.append(
                    _f(
                        "medium",
                        "unpinned",
                        r.name,
                        r.where,
                        f"'{r.raw}' is not pinned; every install can resolve a different version",
                        "pin with == in a lock/requirements file (pip-compile, uv pip compile, uv lock)",
                    )
                )
            elif not ops & {"==", "==="} and r.group.endswith(".txt"):
                out.append(
                    _f(
                        "low",
                        "range_only",
                        r.name,
                        r.where,
                        f"'{r.raw}' is a range in a requirements file; deployments are not reproducible",
                        "keep ranges in requirements.in / pyproject and compile a pinned lock",
                    )
                )
        elif not r.specs:
            out.append(
                _f(
                    "low",
                    "no_lower_bound",
                    r.name,
                    r.where,
                    f"library dependency '{r.raw}' has no lower bound",
                    "add >= the oldest version you test against",
                )
            )
        elif ops & {"==", "==="}:
            out.append(
                _f(
                    "medium",
                    "lib_pinned",
                    r.name,
                    r.where,
                    f"library pins '{r.raw}' exactly; it cannot be installed next to packages needing another version",
                    "use a range (>=X.Y) and pin only in your lock file",
                )
            )
        elif ops & {"<", "<="} and r.group == "project.dependencies":
            out.append(
                _f(
                    "info",
                    "upper_cap",
                    r.name,
                    r.where,
                    f"'{r.raw}' caps the upper version",
                    "keep caps only for known breakage; they cause resolver conflicts",
                )
            )

    # duplicates within one file/group (same marker)
    seen: dict[tuple, Req] = {}
    for r in reqs:
        if not r.name:
            continue
        key = (r.source, r.group, r.name, r.marker)
        if key in seen:
            out.append(
                _f(
                    "medium",
                    "duplicate",
                    r.name,
                    r.where,
                    f"'{r.name}' listed twice in {r.group} (also {seen[key].where})",
                    "keep one entry",
                )
            )
        else:
            seen[key] = r

    # conflicts across all sources (requirements without markers)
    by_name: dict[str, list[Req]] = {}
    for r in reqs:
        if r.name and not r.marker and r.specs:
            by_name.setdefault(r.name, []).append(r)
    for name, group in sorted(by_name.items()):
        out += _conflicts(name, group)

    if locked is not None:
        for r in reqs:
            if not r.name or r.name == project_name or r.url or r.source.endswith(".txt") or r.marker:
                continue
            versions = locked.get(r.name)
            if not versions:
                out.append(
                    _f(
                        "medium",
                        "lock.missing",
                        r.name,
                        r.where,
                        f"'{r.name}' is declared but not in uv.lock",
                        "run uv lock and commit the result",
                    )
                )
            elif r.specs and not any(all(satisfies(v, op, s) for op, s in r.specs) for v in versions):
                out.append(
                    _f(
                        "high",
                        "lock.mismatch",
                        r.name,
                        r.where,
                        f"uv.lock has {r.name} {', '.join(versions)} which does not satisfy '{r.raw}'",
                        "run uv lock (uv sync --locked fails in CI otherwise)",
                    )
                )
        for name, versions in sorted(locked.items()):
            if len(set(versions)) > 1:
                out.append(
                    _f(
                        "info",
                        "lock.multiple_versions",
                        name,
                        "uv.lock",
                        f"{name} locked at several versions ({', '.join(versions)}) for different markers",
                        "expected for forked resolutions; check it is intended",
                    )
                )
    return out


def _conflicts(name: str, group: list[Req]) -> list[dict]:
    specs = [(op, v, r) for r in group for op, v in r.specs]
    pins = [(v, r) for op, v, r in specs if op in ("==", "===") and not v.endswith(".*")]
    sources = ", ".join(sorted({f"{r.where} ({r.raw})" for r in group}))
    if pins:
        for v, r in pins:
            bad = [(op, s, o) for op, s, o in specs if not satisfies(v, op, s)]
            if bad:
                return [
                    _f(
                        "high",
                        "conflict",
                        name,
                        r.where,
                        f"{name}=={v} contradicts {bad[0][0]}{bad[0][1]} ({bad[0][2].where}); sources: {sources}",
                        "align the specifiers; generate pins from one input file",
                    )
                ]
        return []
    lower, upper = _bounds([(op, v) for op, v, _ in specs])
    if lower and upper:
        lower_ok = all(satisfies(lower, op, s) for op, s, _ in specs if op in ("<", "<="))
        if vkey(lower) > vkey(upper) or not lower_ok:
            return [
                _f(
                    "high",
                    "conflict",
                    name,
                    group[0].where,
                    f"no version of {name} satisfies all of: {sources}",
                    "align the specifiers",
                )
            ]
    return []


def discover(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for p in paths:
        if p.is_dir():
            for pattern in ("requirements*.txt", "requirements/*.txt", "pyproject.toml", "uv.lock"):
                files += sorted(p.glob(pattern))
        else:
            files.append(p)
    return files


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "paths", nargs="*", type=Path, default=[Path(".")], help="files or project directories (default: .)"
    )
    ap.add_argument(
        "--mode",
        choices=["auto", "app", "lib"],
        default="auto",
        help="rules for [project] dependencies: lib (ranges, the auto default) or app (pins)",
    )
    ap.add_argument("--json", action="store_true", help="print JSON")
    ap.add_argument("--fail-on", choices=SEVERITIES, default="medium", help="exit 1 at or above (default: medium)")
    ap.add_argument("--ignore", action="append", default=[], metavar="CHECK", help="skip a check id (repeatable)")
    args = ap.parse_args(argv)
    findings: list[dict] = []
    reqs: list[Req] = []
    locked = None
    project_name = ""
    files = discover(args.paths)
    if not files:
        print("error: no requirements*.txt, pyproject.toml or uv.lock found", file=sys.stderr)
        return 2
    seen: set = set()
    try:
        for f in files:
            if f.name == "uv.lock":
                locked = read_uv_lock(f)
            elif f.suffix == ".toml":
                new, project_name = read_pyproject(f, "app" if args.mode == "app" else "lib")
                reqs += new
            else:
                reqs += read_requirements(f, findings, seen)
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    findings += check(reqs, locked, project_name)
    findings = [f for f in findings if f["check"] not in args.ignore]
    findings.sort(key=lambda f: (-SEVERITIES.index(f["severity"]), f["package"]))
    rank = SEVERITIES.index(args.fail_on)
    failing = [f for f in findings if SEVERITIES.index(f["severity"]) >= rank]
    if args.json:
        print(
            json.dumps(
                {
                    "files": [str(f) for f in files],
                    "requirements": len(reqs),
                    "findings": findings,
                    "failing": len(failing),
                },
                indent=2,
            )
        )
    else:
        print(f"dependency check: {len(reqs)} requirements in {len(files)} files, {len(findings)} findings")
        for f in findings:
            pkg = f" {f['package']}" if f["package"] else ""
            print(f"{f['severity'].upper():6} {f['check']}{pkg} [{f['where']}]: {f['message']}")
            if f["fix"]:
                print(f"       -> {f['fix']}")
    return 1 if failing else 0


if __name__ == "__main__":
    sys.exit(main())
