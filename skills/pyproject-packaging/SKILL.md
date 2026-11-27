---
name: pyproject-packaging
description: Write, review and fix pyproject.toml for Python packages - PEP 621 [project] metadata, choosing a build backend (hatchling, setuptools, flit-core, pdm-backend, uv_build, poetry-core, maturin), single-source versioning, SPDX license expressions and license-files (PEP 639), requires-python, trove classifiers, optional dependencies and dependency groups, console-script entry points, src layout and building/publishing with python -m build and twine or trusted publishing. Includes a lint script that finds missing metadata, an unpinned or missing build-system, invalid or deprecated classifiers, broken entry points and missing requires-python. Use when the user creates or edits a pyproject.toml, migrates from setup.py/setup.cfg or [tool.poetry], gets "invalid classifier" or "License classifiers have been superseded" errors from PyPI, or asks how to package or publish a Python library or CLI.
license: MIT
compatibility: Python 3.8+ to run; parsing TOML needs Python 3.11+ (tomllib) or the tomli package. Offline, read-only.
metadata:
  author: Saizul Amin
  version: "0.1.0"
---

# pyproject.toml packaging

Get a package's `pyproject.toml` correct and boring: standard metadata, a pinned build
backend, a clear version source and entry points that work after `pip install`.

Paths below are relative to this skill's folder (in Claude Code: `${CLAUDE_SKILL_DIR}`).

## When to use

- Creating or reviewing `pyproject.toml` for a library, CLI or application
- Migrating `setup.py` / `setup.cfg` / `[tool.poetry]` metadata to `[project]`
- PyPI or `twine check` rejects the upload (classifiers, license, readme)
- "How do I add a command-line entry point / optional extras / a version?"
- Choosing or switching a build backend

## When not to use

- Starting a brand-new project from nothing: `project-scaffold` generates the full layout
- Pinning, auditing or deduplicating dependencies: `dependency-hygiene`
- Type checker configuration (`[tool.mypy]`, pyright): `typing-adoption`
- Test configuration beyond `[tool.pytest.ini_options]` basics: `pytest-patterns`

## Workflow

1. **Read the project.** Look at `pyproject.toml`, `setup.py`, `setup.cfg`, the package
   layout (`src/<pkg>/` or flat), `README*`, `LICENSE*` and how the version is defined
   (`__version__`, git tags). Ask whether it is a library (published to PyPI) or an
   application (deployed); that changes how strict dependency bounds should be.
2. **Run the linter (read-only).**
   ```bash
   python3 scripts/lint_pyproject.py .                 # directory or path to pyproject.toml
   python3 scripts/lint_pyproject.py pyproject.toml --json
   python3 scripts/lint_pyproject.py . --fail-on low --ignore project.urls
   ```
   Exit 1 = findings at or above `--fail-on` (default `medium`), 2 = unreadable TOML or no
   TOML parser (Python < 3.11 without `tomli`). The check ids and fixes are explained in
   [references/checks.md](references/checks.md).
3. **Fix in this order.**
   1. `build-system.*`: without a correct `[build-system]` nothing else matters.
   2. `project.name`, `project.version`, `project.dynamic`, `entry_points.*`: the build
      or the installed command breaks.
   3. `classifiers.*`, `project.license`, `project.readme`: PyPI rejects or misrenders.
   4. `project.requires_python`: users on old interpreters get broken installs.
   5. Info items (urls, authors, legacy `setup.py`) when the user wants polish.
4. **Pick the backend if there is a choice.** Default to `hatchling` for pure Python,
   `setuptools` when the project already uses it or has C extensions with existing
   `setup.py` logic, `maturin` for Rust, `scikit-build-core` for CMake. Use `uv_build`
   only when the team uses uv and wants its strict src-layout defaults. Comparison and
   version-source recipes are in [references/backends.md](references/backends.md).
5. **Write the change.** Start from the annotated example in
   [references/pyproject-example.md](references/pyproject-example.md). Rules:
   - `license = "MIT"` (SPDX string) plus `license-files = ["LICENSE"]`; no `License ::`
     classifiers with it.
   - `requires-python = ">=3.X"` with no upper cap.
   - Library dependencies use lower bounds (`httpx>=0.27`), never `==`; apps pin in a lock file.
   - Dev tools go in `[dependency-groups]` (PEP 735), user-facing extras in
     `[project.optional-dependencies]`.
   - Entry points: `[project.scripts] mytool = "mypkg.cli:main"`.
   Show the diff and wait for the user's confirmation before editing.
6. **Verify the build.**
   ```bash
   python -m pip install build twine
   python -m build                       # sdist + wheel in dist/
   python -m twine check dist/*
   python -m zipfile -l dist/*.whl       # package files, py.typed, no tests/ or secrets
   python -m venv /tmp/t && /tmp/t/bin/pip install dist/*.whl && /tmp/t/bin/mytool --help
   python3 scripts/lint_pyproject.py .
   ```
   Publishing: prefer PyPI trusted publishing from CI over API tokens; never paste tokens
   into chat or commit `.pypirc`.

## Output

```
pyproject lint: 1 high, 2 medium, 1 low, 2 info
HIGH   classifiers.license: License :: classifiers next to an SPDX license expression
MEDIUM build-system.unpinned: build requirement 'setuptools' has no version bound
MEDIUM project.requires_python: no requires-python
LOW    project.readme: no readme

Proposed pyproject.toml changes (diff), then: python -m build && twine check dist/* passed.
```
