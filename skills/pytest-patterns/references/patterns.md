# pytest patterns

## Configuration (pyproject.toml)

```toml
[tool.pytest.ini_options]
minversion = "8.0"
testpaths = ["tests"]
addopts = ["-ra", "--strict-markers", "--strict-config", "--import-mode=importlib"]
xfail_strict = true
filterwarnings = ["error"]          # turn on once the suite is warning-free
markers = [
  "slow: takes more than a second (deselect with -m 'not slow')",
  "integration: needs external services",
]
```

## Fixtures

```python
# tests/conftest.py - shared fixtures; keep module-specific ones in the module
import pytest


@pytest.fixture
def user_factory(db):
    created = []

    def make(**overrides):
        user = db.create_user(**{"name": "Ada", "active": True, **overrides})
        created.append(user)
        return user

    yield make
    for u in created:  # teardown runs even if the test fails
        db.delete_user(u.id)


@pytest.fixture(scope="session")
def schema_sql():  # expensive and immutable -> session scope
    return load_schema()
```

Scope rules: `function` (default) for anything mutable; `module`/`session` only for
read-only or expensive resources. A wider-scoped fixture cannot use a narrower one.

## parametrize

```python
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1.5", 1.5),
        (" 2 ", 2.0),
        pytest.param("1e3", 1000.0, id="scientific"),
        pytest.param("abc", None, marks=pytest.mark.xfail(raises=ValueError, strict=True), id="invalid"),
    ],
)
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == expected
```

Indirect parametrization feeds values into a fixture: `@pytest.mark.parametrize("db", ["sqlite", "postgres"], indirect=True)`.

## Built-in fixtures

```python
def test_writes_report(tmp_path):
    out = tmp_path / "report.md"
    write_report(out)
    assert out.read_text().startswith("# Report")


def test_reads_env(monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.delenv("HTTP_PROXY", raising=False)
    monkeypatch.setattr("mypkg.clock.now", lambda: FIXED)
    monkeypatch.chdir(tmp_path)  # (with tmp_path in the signature)
    assert load_settings().env == "test"


def test_cli_output(capsys):
    main(["--version"])
    assert capsys.readouterr().out.strip() == "1.2.0"


def test_logs_warning(caplog):
    with caplog.at_level("WARNING", logger="mypkg"):
        sync()
    assert "retrying" in caplog.text
```

## Exceptions and warnings

```python
with pytest.raises(ValueError, match=r"amount must be >= 0"):
    refund(-1)

with pytest.warns(DeprecationWarning, match="use fetch_all"):
    fetch()

excinfo = pytest.raises(HTTPError, client.get, "/missing")  # or as a context manager
assert excinfo.value.status == 404
```

## Mocking at the boundary

```python
from unittest import mock


def test_sends_webhook(monkeypatch):
    sent = []
    monkeypatch.setattr("mypkg.notify.post_json", lambda url, body: sent.append(body))
    close_order(order_id=7)
    assert sent == [{"order": 7, "status": "closed"}]


def test_retries_once():
    with mock.patch("mypkg.client.httpx.get", side_effect=[TimeoutError, ok_response]) as get:
        assert fetch_status() == "ok"
    assert get.call_count == 2
```

Use `autospec=True` (`mock.create_autospec`) so mocks fail on wrong signatures. For HTTP,
`respx` (httpx) or `responses` (requests) are clearer than patching.

## Time and waiting

Replace `time.sleep` with a poll that has a deadline:

```python
def wait_for(cond, timeout=2.0, interval=0.01):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if cond():
            return
        time.sleep(interval)
    raise AssertionError("condition not met within timeout")
```

or freeze time with `time-machine` / `freezegun`, or inject a clock function.

## Async

With `pytest-asyncio` (`asyncio_mode = "auto"` in config) or `anyio` (`@pytest.mark.anyio`):

```python
async def test_fetch(httpx_mock):
    assert await fetch("https://example.com") == 200
```

## unittest migration

`self.assertEqual(a, b)` -> `assert a == b`; `setUp` -> fixture; `assertRaises` ->
`pytest.raises`; `@unittest.skipIf` -> `@pytest.mark.skipif(..., reason=...)`. pytest runs
`TestCase` classes unchanged, so migrate file by file.

## Useful flags

`-x` stop at first failure, `--lf` last failed, `-k expr`, `-m "not slow"`, `--durations=10`,
`-n auto` (pytest-xdist), `-p no:cacheprovider`, `--cov=mypkg --cov-branch` (pytest-cov).
