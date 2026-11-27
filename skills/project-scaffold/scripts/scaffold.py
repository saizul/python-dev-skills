#!/usr/bin/env python3
"""Generate a modern src-layout Python project: pyproject.toml, package, tests, ruff, CI.

Creates (relative to DIR/NAME):
  pyproject.toml            PEP 621 metadata, build backend, ruff, pytest and mypy config
  src/<pkg>/__init__.py     __version__ from installed metadata
  src/<pkg>/core.py         an example function
  src/<pkg>/py.typed        marks the package as typed (PEP 561)
  src/<pkg>/cli.py, __main__.py   with --cli: argparse entry point + [project.scripts]
  tests/test_core.py (+ tests/test_cli.py)
  README.md, CHANGELOG.md, LICENSE (MIT only), .gitignore
  .github/workflows/ci.yml  ruff, mypy and pytest on a Python version matrix (skip with --no-ci)

Dry run by default: prints the files it would create. Pass --write to create them.
Existing files are never overwritten unless --force is given.
Exit codes: 0 = ok, 1 = would overwrite existing files, 2 = invalid arguments.
"""

from __future__ import annotations

import argparse
import json
import keyword
import re
import sys
from datetime import date
from pathlib import Path

LATEST_PYTHON_MINOR = 14
NAME_RE = re.compile(r"^([A-Z0-9]|[A-Z0-9][A-Z0-9._-]*[A-Z0-9])$", re.I)
BACKENDS = {
    "hatchling": ('requires = ["hatchling>=1.27"]', 'build-backend = "hatchling.build"'),
    "setuptools": ('requires = ["setuptools>=77"]', 'build-backend = "setuptools.build_meta"'),
    "uv_build": ('requires = ["uv_build>=0.8.0"]', 'build-backend = "uv_build"'),
}

MIT = """MIT License

Copyright (c) {year} {author}

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

GITIGNORE = """__pycache__/
*.py[cod]
.venv/
venv/
build/
dist/
*.egg-info/
.pytest_cache/
.ruff_cache/
.mypy_cache/
.coverage
htmlcov/
.env
.DS_Store
"""


def import_name(dist: str) -> str:
    return re.sub(r"[-.]+", "_", dist).lower()


def _toml_str(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)  # JSON strings are valid TOML basic strings


def _py_str(value: str) -> str:
    """Python string literal in the quote style ruff format prefers."""
    if '"' in value and "'" not in value and "\\" not in value and value.isprintable():
        return "'" + value + "'"
    return json.dumps(value, ensure_ascii=False)


def render(opts: argparse.Namespace) -> dict[str, str]:
    pkg = opts.package
    dist = opts.name
    py_min = int(opts.python.split(".")[1])
    versions = [f"3.{m}" for m in range(py_min, LATEST_PYTHON_MINOR + 1)]
    requires, backend = BACKENDS[opts.backend]
    classifiers = ["Programming Language :: Python :: 3"] + [f"Programming Language :: Python :: {v}" for v in versions]
    classifiers += ["Operating System :: OS Independent", "Typing :: Typed"]
    cls = "\n".join(f"  {_toml_str(c)}," for c in classifiers)
    license_lines = ""
    if opts.license != "none":
        license_lines = f"license = {_toml_str(opts.license)}\n"
        if opts.license == "MIT":
            license_lines += 'license-files = ["LICENSE"]\n'
    scripts = f'\n[project.scripts]\n{_toml_str(dist)} = "{pkg}.cli:main"\n' if opts.cli else ""
    backend_cfg = ""
    if opts.backend == "hatchling":
        backend_cfg = f'\n[tool.hatch.build.targets.wheel]\npackages = ["src/{pkg}"]\n'
    elif opts.backend == "setuptools":
        backend_cfg = f'\n[tool.setuptools.package-data]\n{pkg} = ["py.typed"]\n'
    elif opts.backend == "uv_build" and pkg != import_name(dist):
        backend_cfg = f'\n[tool.uv.build-backend]\nmodule-name = "{pkg}"\n'
    pyproject = f"""[build-system]
{requires}
{backend}

[project]
name = {_toml_str(dist)}
version = "0.1.0"
description = {_toml_str(opts.description)}
readme = "README.md"
requires-python = ">={opts.python}"
{license_lines}authors = [{{ name = {_toml_str(opts.author)} }}]
classifiers = [
{cls}
]
dependencies = []
{scripts}
[project.urls]
Homepage = "https://example.com/{dist}"
Source = "https://github.com/OWNER/{dist}"
Issues = "https://github.com/OWNER/{dist}/issues"

[dependency-groups]
dev = ["pytest>=8", "ruff>=0.8", "mypy>=1.13"]
{backend_cfg}
[tool.ruff]
line-length = 100
target-version = "py3{py_min}"

[tool.ruff.lint]
select = ["E", "F", "W", "I", "B", "UP", "SIM", "RUF"]
ignore = ["E501"]  # the formatter handles line length; long strings are allowed

[tool.pytest.ini_options]
minversion = "8.0"
testpaths = ["tests"]
pythonpath = ["src"]
addopts = ["-ra", "--strict-markers", "--strict-config"]
xfail_strict = true
filterwarnings = ["error"]

[tool.mypy]
files = ["src", "tests"]
strict = true
"""
    files: dict[str, str] = {"pyproject.toml": pyproject}
    files[f"src/{pkg}/__init__.py"] = f'''"""{opts.description.replace(chr(34), chr(39))}"""

from importlib.metadata import PackageNotFoundError, version

from {pkg}.core import greet

try:
    __version__ = version({_py_str(dist)})
except PackageNotFoundError:  # running from a source checkout without installing
    __version__ = "0.0.0"

__all__ = ["__version__", "greet"]
'''
    files[f"src/{pkg}/core.py"] = '''"""Core functionality. Replace this example with your own code."""


def greet(name: str, *, excited: bool = False) -> str:
    """Return a greeting for ``name``.

    >>> greet("Ada")
    'Hello, Ada.'
    """
    if not name.strip():
        raise ValueError("name must not be empty")
    return f"Hello, {name}{'!' if excited else '.'}"
'''
    files[f"src/{pkg}/py.typed"] = ""
    files["tests/test_core.py"] = f"""import pytest

from {pkg} import greet


@pytest.mark.parametrize(
    ("name", "excited", "expected"),
    [
        ("Ada", False, "Hello, Ada."),
        ("Ada", True, "Hello, Ada!"),
    ],
)
def test_greet(name: str, excited: bool, expected: str) -> None:
    assert greet(name, excited=excited) == expected


def test_greet_rejects_empty_name() -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        greet("  ")
"""
    if opts.cli:
        files[f"src/{pkg}/cli.py"] = f'''"""Command-line interface: ``{dist} NAME [--excited] [--json]``."""

from __future__ import annotations

import argparse
import json
import sys

from {pkg} import __version__
from {pkg}.core import greet


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog={_py_str(dist)},
        description={_py_str(opts.description)},
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {{__version__}}")
    parser.add_argument("name", help="who to greet")
    parser.add_argument("--excited", action="store_true", help="end with an exclamation mark")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        message = greet(args.name, excited=args.excited)
    except ValueError as exc:
        print(f"{{parser.prog}}: error: {{exc}}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({{"message": message}}))
    else:
        print(message)
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''
        files[f"src/{pkg}/__main__.py"] = f"""import sys

from {pkg}.cli import main

sys.exit(main())
"""
        files["tests/test_cli.py"] = f"""import json

import pytest

from {pkg}.cli import main


def test_prints_greeting(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["Ada"]) == 0
    assert capsys.readouterr().out == "Hello, Ada.\\n"


def test_json_output(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["Ada", "--excited", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {{"message": "Hello, Ada!"}}


def test_empty_name_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([" "]) == 2
    assert "must not be empty" in capsys.readouterr().err
"""
    usage = f"\n## Usage\n\n```bash\n{dist} Ada --excited\n```\n" if opts.cli else ""
    files["README.md"] = f"""# {dist}

{opts.description}

## Install

```bash
pip install {dist}
```
{usage}
```python
from {pkg} import greet

print(greet("Ada"))
```

## Development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e . --group dev      # pip 25.1+; or: uv sync
ruff check . && ruff format --check .
mypy
pytest
```
"""
    files["CHANGELOG.md"] = (
        f"# Changelog\n\n## [Unreleased]\n\n## [0.1.0] - {date.today().isoformat()}\n\n- Initial release.\n"
    )
    files[".gitignore"] = GITIGNORE
    if opts.license == "MIT":
        files["LICENSE"] = MIT.format(year=date.today().year, author=opts.author)
    if not opts.no_ci:
        matrix = ", ".join(f'"{v}"' for v in versions)
        files[".github/workflows/ci.yml"] = f"""name: CI

on:
  push:
    branches: [main]
  pull_request:

permissions:
  contents: read

jobs:
  test:
    runs-on: ubuntu-latest
    strategy:
      fail-fast: false
      matrix:
        python-version: [{matrix}]
    steps:
      - uses: actions/checkout@v5
      - uses: actions/setup-python@v6
        with:
          python-version: ${{{{ matrix.python-version }}}}
      - name: Install
        run: |
          python -m pip install --upgrade pip
          pip install -e . --group dev
      - run: ruff check .
      - run: ruff format --check .
      - run: mypy
      - run: pytest
      - name: Build
        run: |
          pip install build twine
          python -m build
          python -m twine check dist/*
"""
    return files


def validate(opts: argparse.Namespace) -> list[str]:
    errors = []
    if not NAME_RE.match(opts.name):
        errors.append(f"invalid distribution name {opts.name!r} (letters, digits, - _ .)")
    if not opts.package.isidentifier() or keyword.iskeyword(opts.package):
        errors.append(f"invalid import name {opts.package!r}; pass --package")
    m = re.match(r"^3\.(\d+)$", opts.python)
    if not m or not 8 <= int(m.group(1)) <= LATEST_PYTHON_MINOR:
        errors.append(f"--python must be 3.8 .. 3.{LATEST_PYTHON_MINOR}, got {opts.python!r}")
    if opts.backend == "uv_build" and opts.package != import_name(opts.name) and "." in opts.package:
        errors.append("uv_build needs a plain module name")
    return errors


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("name", help="distribution name, e.g. acme-report")
    p.add_argument("--dir", type=Path, default=Path("."), help="parent directory (default: .)")
    p.add_argument("--package", help="import name (default: name with - and . replaced by _)")
    p.add_argument("--description", default="A short description of the project.", help="one-line summary")
    p.add_argument("--author", default="Your Name", help="author name for metadata and LICENSE")
    p.add_argument("--python", default="3.10", help="minimum Python version (default: 3.10)")
    p.add_argument(
        "--backend", choices=sorted(BACKENDS), default="hatchling", help="build backend (default: hatchling)"
    )
    p.add_argument("--license", default="MIT", help="SPDX id; only MIT writes a LICENSE file; 'none' to omit")
    p.add_argument("--cli", action="store_true", help="add an argparse CLI and a console-script entry point")
    p.add_argument("--no-ci", action="store_true", help="do not create .github/workflows/ci.yml")
    p.add_argument("--write", action="store_true", help="create the files (default: dry run)")
    p.add_argument("--force", action="store_true", help="overwrite files that already exist")
    p.add_argument("--json", action="store_true", help="print JSON")
    args = p.parse_args(argv)
    args.package = args.package or import_name(args.name)
    errors = validate(args)
    if errors:
        for e in errors:
            print(f"error: {e}", file=sys.stderr)
        return 2
    root = args.dir / args.name
    files = render(args)
    existing = sorted(rel for rel in files if (root / rel).exists())
    if existing and not args.force:
        msg = f"{len(existing)} files already exist in {root}: {', '.join(existing[:5])}; use --force to overwrite"
        if args.json:
            print(json.dumps({"root": str(root), "written": False, "existing": existing, "error": msg}, indent=2))
        else:
            print(f"error: {msg}", file=sys.stderr)
        return 1
    if args.write:
        for rel, content in files.items():
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
    if args.json:
        print(json.dumps({"root": str(root), "written": args.write, "files": sorted(files)}, indent=2))
    else:
        verb = "created" if args.write else "would create"
        print(f"{verb} {len(files)} files in {root}/ (backend {args.backend}, Python >= {args.python})")
        for rel in sorted(files):
            print(f"  {rel}")
        if not args.write:
            print("\ndry run: re-run with --write to create the files")
        else:
            print(f"\nnext: cd {root} && git init && python -m venv .venv && . .venv/bin/activate")
            print("      pip install -e . --group dev && pytest")
    return 0


if __name__ == "__main__":
    sys.exit(main())
