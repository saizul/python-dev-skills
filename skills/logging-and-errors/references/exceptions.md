# Exceptions

## A package hierarchy

```python
class AcmeError(Exception):
    """Base class: callers can catch everything from this package with one clause."""


class ConfigError(AcmeError):
    pass


class RemoteError(AcmeError):
    def __init__(self, service: str, status: int) -> None:
        super().__init__(f"{service} returned HTTP {status}")
        self.service = service
        self.status = status


class RetryableError(RemoteError):
    """Transient: safe for callers to retry."""
```

Keep the hierarchy shallow; subclass built-ins when the meaning matches
(`class NotFound(AcmeError, LookupError)`).

## Chaining

```python
try:
    port = int(raw)
except ValueError as exc:
    raise ConfigError(f"PORT must be a number, got {raw!r}") from exc
```

- `from exc`: "The above exception was the direct cause of the following exception".
- No `from` inside `except`: "During handling of the above exception, another exception
  occurred" - reads like a bug in the handler.
- `from None`: hides the cause; only when it adds nothing (e.g. a `KeyError` from a lookup
  you translate into a clear message).

## Re-raising

```python
except DatabaseError:
    logger.exception("write failed", extra={"table": table})
    raise            # same exception, original traceback
```

Log or raise, rarely both at every layer: logging the same exception at five levels
creates five copies in the log platform. Log where it is handled.

## Catch narrowly

```python
# Bad: hides typos, KeyboardInterrupt (bare except), and real bugs
try:
    data = load(path)
except:
    data = {}

# Good
try:
    data = load(path)
except FileNotFoundError:
    data = {}
```

Intentional ignore: `with contextlib.suppress(FileNotFoundError): path.unlink()`
(or `path.unlink(missing_ok=True)`).

Top-level boundaries (a worker loop, a request handler, `main()`) are the one place for
`except Exception`: log with traceback, report, and continue or exit non-zero.

## Context on exceptions (3.11+)

```python
try:
    process(row)
except ValueError as exc:
    exc.add_note(f"while processing row {i} of {path}")
    raise
```

Exception groups for concurrent work (`asyncio.TaskGroup` raises `ExceptionGroup`):

```python
try:
    async with asyncio.TaskGroup() as tg:
        for url in urls:
            tg.create_task(fetch(url))
except* TimeoutError as eg:
    logger.warning("%d fetches timed out", len(eg.exceptions))
```

## Cleanup

`try/finally` or context managers (`with`, `contextlib.ExitStack`) for resources.
Do not `return` inside `finally`; it swallows the exception (a SyntaxWarning since 3.14).

## Retries

- Retry only transient failures: timeouts, connection resets, HTTP 408/425/429/502/503/504.
- Bound attempts and total time. Use capped exponential backoff with jitter so clients do
  not retry in lockstep. Respect `Retry-After`.
- Only for idempotent operations, or with an idempotency key the server deduplicates.
- Log each retry at warning with the attempt number; raise a chained error at the end.

`assets/retry.py` implements this; `tenacity` equivalent:

```python
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_random_exponential


@retry(
    retry=retry_if_exception_type((TimeoutError, ConnectionError)),
    wait=wait_random_exponential(multiplier=0.5, max=10),
    stop=stop_after_attempt(5),
    reraise=True,
)
def fetch(): ...
```

## Audit rules

| Rule | Severity |
| --- | --- |
| `bare-except`, `swallowed`, `syntax` | high |
| `raise-without-from`, `error-no-traceback`, `unbounded-retry`, `basicconfig-in-library` | medium |
| `raise-e`, `eager-format`, `root-logger`, `generic-raise`, `warn-deprecated`, `exception-outside-except` | low |
| `print-in-library` | info |

Known limits: the audit is per file and syntactic. `swallowed` only fires for broad
handlers whose body is just `pass`/`continue`; `unbounded-retry` fires for `while True`
loops whose handlers never raise, return or break.
