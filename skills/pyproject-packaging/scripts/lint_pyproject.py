#!/usr/bin/env python3
"""Lint a pyproject.toml for packaging problems (PEP 517/518/621/639).

Checks the [build-system] table (missing, unpinned requirements, no backend), the
[project] table (name, version/dynamic, description, readme, license, requires-python,
authors, urls), trove classifiers (unknown categories, license classifiers next to an
SPDX expression, Python versions below requires-python, duplicates) and entry points.

Parsing TOML needs Python 3.11+ (tomllib) or the third-party "tomli" package.
Read-only. Exit codes: 0 = ok, 1 = findings at or above --fail-on, 2 = error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

try:  # Python 3.11+
    import tomllib as _toml
except ModuleNotFoundError:  # pragma: no cover - depends on interpreter
    try:
        import tomli as _toml  # type: ignore[no-redef]
    except ModuleNotFoundError:
        _toml = None

SEVERITIES = ["info", "low", "medium", "high"]
NAME_RE = re.compile(r"^([A-Z0-9]|[A-Z0-9][A-Z0-9._-]*[A-Z0-9])$", re.I)
ENTRY_RE = re.compile(r"^[A-Za-z_][\w]*(\.[A-Za-z_][\w]*)*(:[A-Za-z_][\w]*(\.[A-Za-z_][\w]*)*)?(\s*\[[\w,\s-]*\])?$")
CLASSIFIER_ROOTS = {
    "Development Status",
    "Environment",
    "Framework",
    "Intended Audience",
    "License",
    "Natural Language",
    "Operating System",
    "Private",
    "Programming Language",
    "Topic",
    "Typing",
}
DEV_STATUS = {
    "1 - Planning",
    "2 - Pre-Alpha",
    "3 - Alpha",
    "4 - Beta",
    "5 - Production/Stable",
    "6 - Mature",
    "7 - Inactive",
}
KNOWN_BACKENDS = {
    "setuptools.build_meta": "setuptools",
    "hatchling.build": "hatchling",
    "flit_core.buildapi": "flit-core",
    "pdm.backend": "pdm-backend",
    "poetry.core.masonry.api": "poetry-core",
    "uv_build": "uv-build",
    "maturin": "maturin",
    "scikit_build_core.build": "scikit-build-core",
    "mesonpy": "meson-python",
}
DYNAMIC_OK = {
    "version",
    "description",
    "readme",
    "requires-python",
    "license",
    "license-files",
    "authors",
    "maintainers",
    "keywords",
    "classifiers",
    "urls",
    "scripts",
    "gui-scripts",
    "entry-points",
    "dependencies",
    "optional-dependencies",
    "import-names",
    "import-namespaces",
}
OLDEST_SUPPORTED_PYTHON = (3, 10)  # 3.9 reached end of life in October 2025


class Finding:
    def __init__(self, severity: str, check: str, message: str, fix: str = "") -> None:
        self.severity = severity
        self.check = check
        self.message = message
        self.fix = fix

    def as_dict(self) -> dict:
        return {"severity": self.severity, "check": self.check, "message": self.message, "fix": self.fix}


def _req_name(req: str) -> str:
    m = re.match(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)", req)
    return re.sub(r"[-_.]+", "-", m.group(1)).lower() if m else ""


def _has_version_spec(req: str) -> bool:
    body = req.split(";", 1)[0]
    if "@" in body:  # direct reference (URL) counts as pinned
        return True
    body = re.sub(r"\[[^\]]*\]", "", body)
    return bool(re.search(r"(==|>=|<=|~=|!=|>|<|===)", body))


def _min_python(spec: str) -> tuple[int, int] | None:
    best = None
    for part in spec.split(","):
        m = re.match(r"^\s*(>=|==|~=|>)\s*(\d+)\.(\d+)", part)
        if m:
            ver = (int(m.group(2)), int(m.group(3)))
            if m.group(1) == ">":
                ver = (ver[0], ver[1] + 1)
            best = ver if best is None or ver > best else best
    return best


def lint_data(data: dict, directory: Path | None = None) -> list[Finding]:
    out: list[Finding] = []
    add = out.append

    # [build-system]
    bs = data.get("build-system")
    if not isinstance(bs, dict):
        add(
            Finding(
                "high",
                "build-system.missing",
                "no [build-system] table; build frontends fall back to legacy setuptools behaviour",
                'add [build-system] with requires = ["hatchling>=1.27"] and build-backend = "hatchling.build"',
            )
        )
    else:
        requires = bs.get("requires")
        if not isinstance(requires, list) or not requires:
            add(Finding("high", "build-system.requires", "[build-system] has no 'requires' list", "list the backend"))
            requires = []
        for req in requires:
            if isinstance(req, str) and not _has_version_spec(req):
                add(
                    Finding(
                        "medium",
                        "build-system.unpinned",
                        f"build requirement '{req}' has no version bound",
                        f"add a lower bound, e.g. '{req}>=X.Y' (the version you tested with)",
                    )
                )
        backend = bs.get("build-backend")
        if not backend:
            add(
                Finding(
                    "medium",
                    "build-system.backend",
                    "no build-backend set; pip assumes setuptools.build_meta:__legacy__",
                    "set build-backend explicitly",
                )
            )
        elif backend not in KNOWN_BACKENDS and not bs.get("backend-path"):
            add(Finding("info", "build-system.backend", f"uncommon build backend '{backend}'", "check it is intended"))
        elif backend in KNOWN_BACKENDS:
            dist = KNOWN_BACKENDS[backend]
            names = {_req_name(r) for r in requires if isinstance(r, str)}
            if dist not in names and not bs.get("backend-path"):
                add(
                    Finding(
                        "high",
                        "build-system.backend",
                        f"build-backend '{backend}' but '{dist}' is not in build-system.requires",
                        f"add '{dist}' to requires",
                    )
                )

    project = data.get("project")
    if not isinstance(project, dict):
        if isinstance(data.get("tool", {}).get("poetry"), dict):
            add(
                Finding(
                    "low",
                    "project.poetry_only",
                    "metadata only in [tool.poetry]; Poetry 2 reads the standard [project] table",
                    "move name/version/description/dependencies to [project] (PEP 621)",
                )
            )
        else:
            add(Finding("high", "project.missing", "no [project] table (PEP 621 metadata)", "add [project]"))
        return out

    dynamic = project.get("dynamic", [])
    if not isinstance(dynamic, list):
        add(Finding("high", "project.dynamic", "project.dynamic must be a list of field names", ""))
        dynamic = []
    for field in dynamic:
        if field == "name":
            add(Finding("high", "project.dynamic", "'name' can never be dynamic", "set name statically"))
        elif field not in DYNAMIC_OK:
            add(Finding("medium", "project.dynamic", f"unknown field '{field}' in dynamic", "remove it"))
        elif field in project:
            add(
                Finding(
                    "high",
                    "project.dynamic",
                    f"'{field}' is both set statically and listed in dynamic",
                    "remove one of them",
                )
            )

    name = project.get("name")
    if not name:
        add(Finding("high", "project.name", "project.name is missing", "set a distribution name"))
    elif not isinstance(name, str) or not NAME_RE.match(name):
        add(Finding("high", "project.name", f"invalid distribution name {name!r}", "use letters, digits, - _ ."))

    if "version" not in project and "version" not in dynamic:
        add(
            Finding(
                "high",
                "project.version",
                "no version and 'version' not in dynamic",
                'set version = "0.1.0" or dynamic = ["version"] with your backend\'s version source',
            )
        )
    elif isinstance(project.get("version"), str) and not re.match(
        r"^\d+(\.\d+)*((a|b|rc)\d+)?(\.post\d+)?(\.dev\d+)?(\+[a-z0-9.]+)?$", project["version"], re.I
    ):
        add(Finding("high", "project.version", f"version {project['version']!r} is not PEP 440", "e.g. 1.2.0"))

    if "description" not in project and "description" not in dynamic:
        add(Finding("low", "project.description", "no description (one-line summary on PyPI)", "add description"))
    if "readme" not in project and "readme" not in dynamic:
        add(Finding("low", "project.readme", "no readme; the PyPI page will be empty", 'readme = "README.md"'))
    elif isinstance(project.get("readme"), str) and directory is not None:
        if not (directory / project["readme"]).exists():
            add(Finding("high", "project.readme", f"readme file '{project['readme']}' does not exist", ""))

    lic = project.get("license")
    classifiers = project.get("classifiers", []) if isinstance(project.get("classifiers"), list) else []
    license_classifiers = [c for c in classifiers if isinstance(c, str) and c.startswith("License ::")]
    if lic is None and "license" not in dynamic:
        add(Finding("low", "project.license", "no license declared", 'license = "MIT" (SPDX) and license-files'))
    elif isinstance(lic, dict):
        add(
            Finding(
                "low",
                "project.license",
                "license is a table ({text=...} or {file=...}); deprecated by PEP 639",
                'use an SPDX expression: license = "MIT" and license-files = ["LICENSE"]',
            )
        )
    elif isinstance(lic, str) and license_classifiers:
        add(
            Finding(
                "high",
                "classifiers.license",
                "License :: classifiers next to an SPDX license expression; PEP 639 tools reject this",
                "remove the License :: classifiers",
            )
        )
    if license_classifiers and not isinstance(lic, str):
        add(
            Finding(
                "low",
                "classifiers.license",
                "License :: classifiers are deprecated (PEP 639)",
                'replace with license = "<SPDX>"',
            )
        )

    rp = project.get("requires-python")
    min_py = None
    if rp is None and "requires-python" not in dynamic:
        add(
            Finding(
                "medium",
                "project.requires_python",
                "no requires-python; installers cannot skip releases for old interpreters",
                'requires-python = ">=3.10"',
            )
        )
    elif isinstance(rp, str):
        min_py = _min_python(rp)
        if re.search(r"<\s*=?\s*\d", rp):
            add(
                Finding(
                    "low",
                    "project.requires_python",
                    f"requires-python has an upper cap ({rp}); resolvers backtrack to old releases",
                    "keep only a lower bound",
                )
            )
        if min_py is None:
            add(Finding("medium", "project.requires_python", f"no lower bound in {rp!r}", 'use ">=3.X"'))
        elif min_py < OLDEST_SUPPORTED_PYTHON:
            add(
                Finding(
                    "info",
                    "project.requires_python",
                    f"supports Python {min_py[0]}.{min_py[1]}, which is end of life",
                    "consider raising the minimum",
                )
            )

    if not project.get("authors") and not project.get("maintainers") and "authors" not in dynamic:
        add(Finding("info", "project.authors", "no authors or maintainers", 'authors = [{name = "..."}]'))
    if not project.get("urls") and "urls" not in dynamic:
        add(Finding("info", "project.urls", "no [project.urls] (Homepage, Source, Issues)", "add project.urls"))

    seen: set[str] = set()
    for c in classifiers:
        if not isinstance(c, str):
            add(Finding("high", "classifiers.type", f"classifier {c!r} is not a string", ""))
            continue
        if c in seen:
            add(Finding("low", "classifiers.duplicate", f"duplicate classifier '{c}'", "remove it"))
        seen.add(c)
        parts = [p.strip() for p in c.split("::")]
        if parts[0] not in CLASSIFIER_ROOTS or any(not p for p in parts) or "  " in c:
            add(
                Finding(
                    "medium",
                    "classifiers.unknown",
                    f"'{c}' is not a valid trove classifier; PyPI rejects the upload",
                    "copy classifiers from https://pypi.org/classifiers/",
                )
            )
            continue
        if parts[0] == "Development Status" and (len(parts) != 2 or parts[1] not in DEV_STATUS):
            add(Finding("medium", "classifiers.unknown", f"'{c}' is not a valid Development Status", ""))
        if parts[:2] == ["Programming Language", "Python"] and len(parts) == 3 and min_py:
            m = re.match(r"^(\d+)\.(\d+)$", parts[2])
            if m and (int(m.group(1)), int(m.group(2))) < min_py:
                add(
                    Finding(
                        "low",
                        "classifiers.python",
                        f"classifier for Python {parts[2]} but requires-python is {rp}",
                        "drop the classifier",
                    )
                )

    for table in ("scripts", "gui-scripts"):
        entries = project.get(table, {})
        if isinstance(entries, dict):
            for cmd, target in entries.items():
                if not isinstance(target, str) or not ENTRY_RE.match(target.strip()) or ":" not in target:
                    add(
                        Finding(
                            "high",
                            "entry_points.format",
                            f"[project.{table}] {cmd} = {target!r} is not 'package.module:function'",
                            'e.g. mytool = "mytool.cli:main"',
                        )
                    )
    eps = project.get("entry-points", {})
    if isinstance(eps, dict):
        for group in ("console_scripts", "gui_scripts"):
            if group in eps:
                add(
                    Finding(
                        "high",
                        "entry_points.reserved",
                        f"[project.entry-points.{group}] is not allowed",
                        f"use [project.{group.replace('_', '-')}]",
                    )
                )

    deps = project.get("dependencies", [])
    if isinstance(deps, list):
        for dep in deps:
            if isinstance(dep, str) and re.search(r"==\s*\d", dep.split(";", 1)[0]):
                add(
                    Finding(
                        "low",
                        "dependencies.pinned",
                        f"exact pin '{dep}' in project.dependencies",
                        "libraries should use ranges (>=X); pin in a lock file instead",
                    )
                )

    if directory is not None and (directory / "setup.py").exists():
        add(Finding("info", "legacy.setup_py", "setup.py next to pyproject.toml", "move static metadata to [project]"))
    return out


def load(path: Path) -> tuple[dict, Path]:
    if path.is_dir():
        path = path / "pyproject.toml"
    if _toml is None:
        raise RuntimeError("parsing TOML needs Python 3.11+ (tomllib) or 'pip install tomli'")
    with path.open("rb") as fh:
        return _toml.load(fh), path.parent


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("path", nargs="?", default=".", help="pyproject.toml or a project directory (default: .)")
    p.add_argument("--json", action="store_true", help="print JSON")
    p.add_argument("--fail-on", choices=SEVERITIES, default="medium", help="exit 1 at or above (default: medium)")
    p.add_argument("--ignore", action="append", default=[], metavar="CHECK", help="skip a check id (repeatable)")
    args = p.parse_args(argv)
    try:
        data, directory = load(Path(args.path))
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except ValueError as exc:  # tomllib.TOMLDecodeError subclasses ValueError
        print(f"error: invalid TOML: {exc}", file=sys.stderr)
        return 2
    findings = [f for f in lint_data(data, directory) if f.check not in args.ignore]
    findings.sort(key=lambda f: -SEVERITIES.index(f.severity))
    rank = SEVERITIES.index(args.fail_on)
    failing = [f for f in findings if SEVERITIES.index(f.severity) >= rank]
    if args.json:
        print(json.dumps({"findings": [f.as_dict() for f in findings], "failing": len(failing)}, indent=2))
    else:
        counts = {s: sum(f.severity == s for f in findings) for s in reversed(SEVERITIES)}
        print("pyproject lint: " + ", ".join(f"{n} {s}" for s, n in counts.items()))
        for f in findings:
            print(f"{f.severity.upper():6} {f.check}: {f.message}")
            if f.fix:
                print(f"       -> {f.fix}")
    return 1 if failing else 0


if __name__ == "__main__":
    sys.exit(main())
