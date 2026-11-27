---
name: project-scaffold
description: Start a new Python library or CLI with a modern, tested layout in one command - src layout, pyproject.toml with PEP 621 metadata and a pinned build backend (hatchling, setuptools or uv_build), SPDX license and LICENSE file, py.typed, version read from installed metadata, optional argparse CLI with a console-script entry point, pytest tests that run without installing (pythonpath), ruff lint and format config, strict mypy, PEP 735 dev dependency group, README, CHANGELOG, .gitignore and a GitHub Actions workflow that lints, type-checks, tests on a Python version matrix and builds the wheel. The generator script is a dry run by default and never overwrites files without --force. Use when the user wants to create, bootstrap or scaffold a new Python package, library, tool or CLI, asks for a project template or "cookiecutter"-style setup, or wants to restructure a flat project into src layout.
license: MIT
compatibility: Python 3.8+ standard library only to run the generator. Generated projects target Python 3.8-3.14 (default 3.10+).
metadata:
  author: Saizul Amin
  version: "0.1.0"
---

# Project scaffold

Generate a project that passes its own lint, type check and tests on the first run,
then adapt it. No template engine, no network, no hidden files beyond the list it prints.

Paths below are relative to this skill's folder (in Claude Code: `${CLAUDE_SKILL_DIR}`).

## When to use

- "Create a new Python package / library / CLI called X"
- Bootstrapping a repository with tests, ruff, mypy and CI
- Converting a flat layout (`mypkg/` next to `setup.py`) to `src/` layout (generate into
  a temporary directory and move the code across)

## When not to use

- Fixing an existing `pyproject.toml`: `pyproject-packaging`
- Web application frameworks with their own generators (Django `startproject`, etc.)
- Monorepos with many packages: generate each package, then add a workspace (uv workspaces) by hand

## Workflow

1. **Ask for the essentials** (offer defaults): distribution name (`acme-report`), import
   name (default `acme_report`), one-line description, author, minimum Python (default
   3.10), library or CLI, build backend (default hatchling), license (default MIT).
   Check the name is free on PyPI if the user plans to publish (they can open
   `https://pypi.org/project/<name>/`).
2. **Dry run first** and show the file list:
   ```bash
   python3 scripts/scaffold.py acme-report --dir ~/code --cli \
     --description "Turn CSV exports into Markdown reports" --author "Jane Doe"
   ```
3. **Write** after the user confirms:
   ```bash
   python3 scripts/scaffold.py acme-report --dir ~/code --cli --description "..." --author "Jane Doe" --write
   ```
   Options: `--backend hatchling|setuptools|uv_build`, `--python 3.11`, `--package NAME`,
   `--license Apache-2.0` (non-MIT ids are written to metadata; add the LICENSE text
   yourself), `--license none`, `--no-ci`, `--json`. Exit 1 = files exist (pass `--force`
   only if the user agrees to overwrite), 2 = invalid name or option.
4. **Verify the generated project**:
   ```bash
   cd ~/code/acme-report
   git init
   python -m venv .venv && . .venv/bin/activate
   pip install -e . --group dev        # pip 25.1+; or: uv sync
   ruff check . && ruff format --check . && mypy && pytest
   acme-report Ada --json              # with --cli
   ```
   If pip is older than 25.1, install the tools directly: `pip install -e . pytest ruff mypy`.
5. **Adapt.** Replace the example `greet` function, set the real URLs in
   `[project.urls]` (the generator writes `OWNER` placeholders), add dependencies with
   lower bounds, and remove pieces the user does not want. The layout and every choice
   are explained in [references/layout.md](references/layout.md); for CLI conventions see
   the `cli-design` skill, for packaging details `pyproject-packaging`.
6. **Optional extras** the user may want next: pre-commit hooks, Dependabot, docs (MkDocs),
   coverage, release workflow with PyPI trusted publishing. Snippets are in
   [references/layout.md](references/layout.md).

## Output

```
created 13 files in ~/code/acme-report/ (backend hatchling, Python >= 3.10)
  .github/workflows/ci.yml  .gitignore  CHANGELOG.md  LICENSE  README.md  pyproject.toml
  src/acme_report/{__init__,__main__,cli,core}.py  src/acme_report/py.typed
  tests/test_cli.py  tests/test_core.py

Verified: ruff check, ruff format --check, mypy (strict), pytest (6 passed), `acme-report Ada` works.
Next: replace core.greet, set project.urls, push and watch CI.
```
