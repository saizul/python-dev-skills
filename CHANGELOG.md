# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- `pytest-patterns`: `find_test_smells.py` reports `raises-broad` (medium) for
  `pytest.raises(Exception)` or `BaseException` without `match=`, and `xfail-no-reason`
  (low) for `@pytest.mark.xfail` without a reason.

## [0.1.0] - 2026-11-27

### Added

- `pyproject-packaging`: `lint_pyproject.py` (build-system presence, pins and backend,
  PEP 621 fields, dynamic fields, SPDX license vs License classifiers, requires-python
  caps and minimums, trove classifier structure, entry points); backend comparison,
  version-source recipes and an annotated example.
- `typing-adoption`: `type_report.py` summarizing mypy text/JSON and pyright text/JSON
  output by code, file and directory with fix hints, clean-file listing and a
  `--max-errors` ratchet; mypy/pyright configuration and typing patterns.
- `pytest-patterns`: `find_test_smells.py` (sleep, print, no assertion, broad except,
  always-true asserts, == None/True, skips without reason, /tmp paths, os.environ writes,
  unittest asserts, returning tests); fixture, parametrize, monkeypatch and mocking patterns.
- `cli-design`: argparse template (`assets/cli_template.py`) and `cli_audit.py`
  (exit builtins, os._exit, exit code range, errors on stdout, --version/--json,
  input() without TTY check, destructive commands without --dry-run, shell=True).
- `dependency-hygiene`: `dep_check.py` for requirements files, `[project]` dependencies,
  `[dependency-groups]` and `uv.lock`; `audit_triage.py` for pip-audit JSON.
- `performance-profiling`: `profile_summary.py` for pstats dumps and cProfile text output
  with hotspot, call-count, recursion, I/O-wait and import flags; tool guide and fixes.
- `logging-and-errors`: `log_error_audit.py`, a stdlib JSON logging setup and a retry
  decorator with capped exponential backoff and jitter.
- `project-scaffold`: `scaffold.py` generating a src-layout project with pyproject,
  tests, ruff, strict mypy, optional CLI and GitHub Actions CI.
- Claude Code plugin marketplace manifest, `tools/validate_skills.py`, CI and release workflows.

[Unreleased]: https://github.com/saizul/python-dev-skills/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/saizul/python-dev-skills/releases/tag/v0.1.0
