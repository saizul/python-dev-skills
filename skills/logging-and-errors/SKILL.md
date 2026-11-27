---
name: logging-and-errors
description: Make Python failures diagnosable - per-module loggers with logging.getLogger(__name__), configuring logging once in the application (dictConfig), structured JSON logs with context fields via extra=, lazy %-style messages, log levels, redacting secrets, exception hierarchies for a package, exception chaining with raise ... from, never swallowing errors, exception groups and add_note, and safe retries with capped exponential backoff, jitter and idempotency. Ships a stdlib JSON logging setup and a retry decorator, plus an AST audit script that flags bare except, swallowed exceptions, raise without from, raise e, logger.error without traceback in except blocks, eager f-string log messages, root-logger use and basicConfig in libraries, raising bare Exception and unbounded while-True retry loops. Use when the user adds or cleans up logging, asks for structured/JSON logs, sees "During handling of the above exception, another exception occurred", has silent failures, or wants retry logic for flaky network calls.
license: MIT
compatibility: Python 3.8+ standard library only. The audit reads source with ast and never imports it.
metadata:
  author: Saizul Amin
  version: "0.1.0"
---

# Logging and error handling

Every failure should either be handled on purpose or surface with its full cause, and
every log line should be searchable. Libraries emit; applications configure.

Paths below are relative to this skill's folder (in Claude Code: `${CLAUDE_SKILL_DIR}`).

## When to use

- Adding, reviewing or cleaning up logging in a package or service
- Structured / JSON logs for a log platform (Loki, Datadog, CloudWatch, ELK)
- Silent failures, lost tracebacks, confusing chained tracebacks
- Designing exceptions for a library, or adding retries around network calls

## When not to use

- Command-line exit codes and stderr conventions: `cli-design`
- Performance of logging-heavy hot loops: `performance-profiling`
- Metrics and distributed tracing setup (OpenTelemetry): related, but out of scope here

## Workflow

1. **Classify each module** as library code (imported by others) or application entry
   point (CLI `main`, web app factory, worker). Rules differ: libraries never call
   `basicConfig`, add handlers or print.
2. **Audit (read-only).**
   ```bash
   python3 scripts/log_error_audit.py src/
   python3 scripts/log_error_audit.py src/ --json --fail-on high
   python3 scripts/log_error_audit.py app/ --app --ignore eager-format
   ```
   Files named `cli.py`, `main.py`, `__main__.py`, `manage.py` and files under
   `scripts/`, `tests/` count as application code; `--app` treats everything that way.
   Exit 1 = findings at or above `--fail-on` (default `medium`).
3. **Fix exceptions first** (patterns in [references/exceptions.md](references/exceptions.md)):
   - `bare-except`, `swallowed`: catch the specific exception; if ignoring is intended,
     log at debug and comment why, or use `contextlib.suppress(SpecificError)`.
   - `raise-without-from`: `raise ConfigError("bad port") from exc` keeps the cause;
     `from None` only when the original is noise for the caller.
   - `raise-e` -> bare `raise`. `generic-raise` -> a package exception hierarchy
     (`class AcmeError(Exception)`, subclasses per failure kind).
4. **Then logging** (patterns in [references/logging.md](references/logging.md)):
   - `logger = logging.getLogger(__name__)` in every module; no root-logger calls.
   - `logger.exception("charge failed", extra={"order_id": oid})` inside `except`
     (or `exc_info=True` at another level).
   - Lazy messages: `logger.info("synced %d rows", n)`; context in `extra=` fields.
   - Configure once at startup. For JSON logs copy
     [assets/logging_setup.py](assets/logging_setup.py) into the application and call
     `configure_logging(json_output=True)`.
   - Never log secrets, tokens, full request bodies or personal data; the JSON formatter
     redacts common key names, but do not rely on it alone.
5. **Retries** only for transient errors on idempotent operations. Use
   [assets/retry.py](assets/retry.py) (capped exponential backoff, full jitter, attempt
   limit, chains the last error) or `tenacity`. Fix `unbounded-retry` loops.
   Never retry validation errors, 4xx responses other than 408/425/429, or non-idempotent
   writes without an idempotency key.
6. **Propose the diff**, run the tests, and re-run the audit. Show a sample log line before
   and after.

## Output

```
Error/logging review: src/acme (41 files) - 3 high, 6 medium, 9 low

HIGH   acme/sync.py:88 swallowed: except Exception: pass around the upload
       -> catch httpx.HTTPError, logger.exception("upload failed", extra={"file": name}), re-raise
MEDIUM acme/config.py:31 raise-without-from: raise ConfigError(...) -> add `from exc`
MEDIUM acme/__init__.py:5 basicconfig-in-library -> remove; configure in acme/cli.py
LOW    9 eager-format: f-strings in logger calls -> %-style args

Before: ERROR:root:failed
After:  {"ts": "...", "level": "ERROR", "logger": "acme.sync", "message": "upload failed", "file": "a.csv", "exception": "Traceback ..."}
```
