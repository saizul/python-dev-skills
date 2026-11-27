# Logging

## Library code

```python
import logging

logger = logging.getLogger(__name__)


def sync(rows):
    logger.debug("starting sync of %d rows", len(rows))
    ...
```

- No handlers, no `basicConfig`, no `print`. Optionally
  `logging.getLogger("acme").addHandler(logging.NullHandler())` in the package `__init__`.
- Never set levels on your own loggers; the application decides.

## Application entry point

```python
def main() -> int:
    configure_logging(level=os.environ.get("LOG_LEVEL", "INFO"), json_output=not sys.stderr.isatty())
    ...
```

`assets/logging_setup.py` contains `configure_logging()` and a stdlib `JsonFormatter`.
Alternatives: `structlog` (processors, contextvars binding), `python-json-logger`.

## Levels

| Level | Use for |
| --- | --- |
| DEBUG | Details for developers; off in production |
| INFO | Business events: job started/finished, order paid, counts |
| WARNING | Something unexpected that was handled: retry, fallback, deprecated input |
| ERROR | An operation failed; someone may need to act |
| CRITICAL | The process cannot continue |

## Messages and context

```python
logger.info("order paid", extra={"order_id": order.id, "amount_cents": order.total})
logger.info("synced %d rows from %s", n, source)  # lazy formatting
logger.exception("payment failed", extra={"order_id": order.id})  # inside except
```

- Stable message text (the event) plus fields (the data) makes logs groupable.
- `%`-style arguments are formatted only if the record is emitted; f-strings always are,
  and they break grouping by message in many log platforms.
- `extra` keys must not collide with LogRecord attributes (`message`, `args`, `name`, ...).
- Request/job IDs: set them once with a `contextvars.ContextVar` and a `logging.Filter`
  that copies them onto every record.

```python
request_id: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id.get()
        return True
```

## Never log

Passwords, tokens, API keys, session cookies, `Authorization` headers, full request or
response bodies, personal data (emails, addresses, card numbers). Log IDs instead, and
redact at the source; formatter-level redaction is a safety net.

## Libraries that are too chatty

```python
configure_logging(quiet_loggers=("urllib3", "botocore", "httpx"))
```

## Warnings

`logging.captureWarnings(True)` routes `warnings.warn` to the `py.warnings` logger, so
deprecation warnings show up in production logs.

## Testing logs

```python
def test_logs_retry(caplog):
    with caplog.at_level(logging.WARNING, logger="acme.client"):
        fetch()
    assert any(r.getMessage().startswith("retrying") for r in caplog.records)
```
