---
name: pytest-patterns
description: Write and refactor pytest suites that are fast, isolated and readable - fixtures and scopes, conftest.py layout, factories, parametrize with ids, tmp_path, monkeypatch (setenv, setattr, chdir), capsys/caplog, pytest.raises with match, custom markers with --strict-markers, freezing time, mocking at the boundary, async tests and flaky-test triage. Includes an AST-based scanner that finds test smells without running the tests - time.sleep, print, tests with no assertion, broad except that swallows failures, always-true asserts, pytest.raises(Exception) without match, == None/True, skips and xfails without reasons, hard-coded /tmp paths, os.environ writes that leak between tests and tests that return values. Use when the user writes new tests, asks to review or clean up a test suite, has flaky or slow tests, migrates from unittest, or asks how to use a pytest fixture, parametrize or monkeypatch.
license: MIT
compatibility: Python 3.8+ standard library only. Scans source with ast; never imports or runs the tests.
metadata:
  author: Saizul Amin
  version: "0.1.0"
---

# pytest patterns

Tests that fail for one reason, run in any order and in parallel, and explain the
failure in the assertion message. Prefer pytest's built-in fixtures to hand-written setup.

Paths below are relative to this skill's folder (in Claude Code: `${CLAUDE_SKILL_DIR}`).

## When to use

- Writing tests for new or existing code
- Reviewing a test suite, cleaning up smells, migrating from `unittest`
- Flaky tests (pass alone, fail in CI or with `-n auto`), slow suites
- Questions about fixtures, scopes, `parametrize`, `tmp_path`, `monkeypatch`, markers

## When not to use

- Packaging or `pyproject.toml` metadata: `pyproject-packaging`
- Slow production code (not slow tests): `performance-profiling`
- Setting up a new project with a test folder and CI: `project-scaffold`

## Workflow

1. **Understand the layout.** Read `pyproject.toml` `[tool.pytest.ini_options]` (or
   `pytest.ini`/`tox.ini`), `conftest.py` files and two or three test modules. Run the
   suite once to get the baseline: `pytest -q -ra --durations=10`.
2. **Scan for smells (read-only).**
   ```bash
   python3 scripts/find_test_smells.py tests/
   python3 scripts/find_test_smells.py tests/ --json --fail-on high
   python3 scripts/find_test_smells.py tests/test_api.py --ignore print
   ```
   Directories are scanned for `test_*.py` and `*_test.py`. Exit 1 = findings at or
   above `--fail-on` (default `medium`). Rules and fixes: [references/smells.md](references/smells.md).
3. **Fix by risk.**
   1. `always-true`, `broad-except`, `no-assert`: tests that cannot fail. Fix first;
      they hide real bugs.
   2. `raises-broad`: the test passes on the wrong error. Expect the specific class or
      add `match=`.
   3. `environ-write`, `tmp-path`, `sleep`: isolation and flakiness. Replace with
      `monkeypatch`, `tmp_path`, and polling or fake clocks.
   4. `return-value`, `skip-no-reason`, `xfail-no-reason`, `eq-singleton`, `print`, `unittest-assert`: hygiene.
4. **Write new tests with the patterns** in [references/patterns.md](references/patterns.md):
   - Arrange-act-assert, one behaviour per test, names that state the behaviour
     (`test_refund_rejects_negative_amount`).
   - `@pytest.mark.parametrize` with `ids=` for input tables instead of loops.
   - Fixtures for setup, `yield` fixtures for teardown, the narrowest scope that works.
   - `pytest.raises(ValueError, match="negative")`, never `try/except` in a test.
   - Mock only at boundaries you do not own (HTTP, clock, randomness); patch where the
     name is looked up (`mypkg.billing.httpx`, not `httpx`).
5. **Configure strictly** (see the config block in [references/patterns.md](references/patterns.md)):
   `--strict-markers`, `xfail_strict = true`, `filterwarnings = ["error"]` once warnings are clean.
6. **Flaky tests:** reproduce with `pytest -p no:randomly` vs `pytest -p randomly`
   (pytest-randomly) or `pytest -n 4` (pytest-xdist); check shared state, time, order
   and network. Do not add retries until the cause is known.
7. **Verify:** run the suite, re-run the scanner, and report the before/after counts and
   the slowest tests.

## Output

```
Test review: 212 tests, 3.4 s; 14 findings (5 high, 6 medium, 3 low)

HIGH  tests/test_orders.py:41 test_refund: broad except swallows AssertionError
      -> with pytest.raises(RefundError, match="already refunded"):
HIGH  tests/test_api.py:88 assert (resp.status == 200, "bad status")  always true
MED   tests/test_sync.py:12 time.sleep(2) -> poll with a timeout / freeze time
MED   tests/test_config.py:7 os.environ["APP_ENV"] = "test" -> monkeypatch.setenv

Patches below; afterwards: 0 high, suite 1.3 s (sleep removed).
```
