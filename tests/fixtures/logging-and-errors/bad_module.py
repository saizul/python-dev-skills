# Deliberately bad library module used by tests/test_logging_and_errors.py.
import logging
import time

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)


class ConfigError(Exception):
    pass


def load_port(raw):
    try:
        return int(raw)
    except ValueError:
        raise ConfigError("port must be a number")


def read_config(path):
    try:
        with open(path) as fh:
            return fh.read()
    except:
        return ""


def upload(client, name):
    try:
        client.put(name)
    except Exception:
        pass


def sync(client, rows):
    try:
        client.send(rows)
    except ConnectionError as e:
        logger.error(f"sync failed for {len(rows)} rows")
        raise e


def fetch_forever(client):
    while True:
        try:
            return client.get()
        except TimeoutError:
            time.sleep(1)


def validate(value):
    if value < 0:
        raise Exception("negative")
    logging.info("validated %s", value)
    logger.warn("deprecated call")
    logger.info("value is %s" % value)
    logger.debug("value is {}".format(value))
    print("validated", value)


def after_try(client):
    try:
        client.ping()
    finally:
        client.close()
    logger.exception("this logs NoneType: None")
