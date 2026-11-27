# A clean library module: the audit must report nothing.
import contextlib
import logging
import os

logger = logging.getLogger(__name__)


class ConfigError(Exception):
    pass


def load_port(raw: str) -> int:
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"port must be a number, got {raw!r}") from exc


def lookup(mapping: dict, key: str) -> str:
    try:
        return mapping[key]
    except KeyError:
        raise ConfigError(f"missing key {key}") from None


def sync(client, rows) -> None:
    try:
        client.send(rows)
    except ConnectionError:
        logger.exception("sync failed", extra={"rows": len(rows)})
        raise


def remove(path: str) -> None:
    with contextlib.suppress(FileNotFoundError):
        os.remove(path)


def fetch(client, attempts: int = 3):
    for attempt in range(attempts):
        try:
            return client.get()
        except TimeoutError:
            logger.warning("timeout on attempt %d", attempt + 1)
    raise ConfigError("gave up")


def log_failure(name: str) -> None:
    # helper called from except blocks elsewhere
    logger.exception("operation %s failed", name)


def poll(queue) -> None:
    while True:
        try:
            item = queue.get()
        except LookupError:
            break
        logger.info("got %s", item, exc_info=False)
        logger.error("item failed: %s", item)
