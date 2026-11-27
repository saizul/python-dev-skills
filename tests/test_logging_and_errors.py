import io
import json
import logging

import pytest

from conftest import FIXTURES, load_script, run_script

SKILL = "logging-and-errors"
SCRIPT = "log_error_audit.py"
mod = load_script(SKILL, SCRIPT)
setup = load_script(SKILL, "logging_setup.py", folder="assets")
retry_mod = load_script(SKILL, "retry.py", folder="assets")
DIR = FIXTURES / SKILL


def audit(name, library=True):
    path = DIR / name
    return mod.audit_source(path.read_text(), str(path), library)


def rule_lines(findings):
    return {(f["rule"], f["line"]) for f in findings}


def test_bad_module():
    rules = {f["rule"] for f in audit("bad_module.py")}
    assert rules == {
        "basicconfig-in-library",
        "raise-without-from",
        "bare-except",
        "swallowed",
        "error-no-traceback",
        "eager-format",
        "raise-e",
        "unbounded-retry",
        "generic-raise",
        "root-logger",
        "warn-deprecated",
        "print-in-library",
        "exception-outside-except",
    }
    eager = [f for f in audit("bad_module.py") if f["rule"] == "eager-format"]
    assert len(eager) == 3  # f-string, % and .format


def test_good_module_is_clean():
    assert audit("good_module.py") == []


def test_app_files_skip_library_rules():
    rules = {f["rule"] for f in audit("bad_module.py", library=False)}
    assert not rules & {"basicconfig-in-library", "root-logger", "print-in-library"}
    assert "swallowed" in rules


@pytest.mark.parametrize(
    ("path", "library"),
    [
        ("src/acme/core.py", True),
        ("src/acme/cli.py", False),
        ("src/acme/__main__.py", False),
        ("scripts/backfill.py", False),
        ("tests/test_core.py", False),
    ],
)
def test_library_detection(path, library):
    assert mod.is_library_file(path) is library


def test_main_guard_allows_basic_config_and_print():
    src = "import logging\nif __name__ == '__main__':\n    logging.basicConfig()\n    print('hi')\n"
    assert mod.audit_source(src, "src/acme/tool.py") == []


def test_cli(tmp_path):
    r = run_script(SKILL, SCRIPT, str(DIR / "bad_module.py"), "--json")
    assert r.returncode == 1 and json.loads(r.stdout)["failing"] >= 5
    assert run_script(SKILL, SCRIPT, str(DIR / "good_module.py")).returncode == 0
    app = run_script(SKILL, SCRIPT, str(DIR / "bad_module.py"), "--app", "--ignore", "bare-except", "--json")
    rules = {f["rule"] for f in json.loads(app.stdout)["findings"]}
    assert "bare-except" not in rules and "root-logger" not in rules
    syntax = tmp_path / "broken.py"
    syntax.write_text("def x(:\n")
    assert run_script(SKILL, SCRIPT, str(syntax)).returncode == 1
    assert run_script(SKILL, SCRIPT, str(tmp_path / "missing.py")).returncode == 2


def test_assets_pass_the_audit():
    for name in ("logging_setup.py", "retry.py"):
        path = mod.Path(setup.__file__).parent / name
        assert mod.audit_source(path.read_text(), str(path)) == [], name


# ---- assets/logging_setup.py


def test_json_formatter_fields_and_redaction():
    record = logging.LogRecord("acme.sync", logging.ERROR, __file__, 10, "upload %s failed", ("a.csv",), None)
    record.order_id = 42
    record.token = "abc"
    out = json.loads(setup.JsonFormatter().format(record))
    assert out["message"] == "upload a.csv failed" and out["level"] == "ERROR" and out["logger"] == "acme.sync"
    assert out["order_id"] == 42 and out["token"] == "[REDACTED]"
    assert "args" not in out and "msg" not in out


def test_json_formatter_exception():
    try:
        raise ValueError("boom")
    except ValueError:
        record = logging.LogRecord("x", logging.ERROR, __file__, 1, "failed", (), __import__("sys").exc_info())
    out = json.loads(setup.JsonFormatter().format(record))
    assert out["exc_type"] == "ValueError" and "boom" in out["exception"]


def test_configure_logging_writes_json(monkeypatch):
    buf = io.StringIO()
    monkeypatch.setattr(setup.sys, "stderr", buf)
    root = logging.getLogger()
    saved = root.handlers[:], root.level
    try:
        setup.configure_logging(level="INFO", json_output=True, quiet_loggers=("noisy",))
        logging.getLogger("acme").info("hello", extra={"user_id": 7})
        logging.getLogger("noisy").info("hidden")
    finally:
        root.handlers, root.level = saved[0], saved[1]
        logging.captureWarnings(False)
    lines = [json.loads(line) for line in buf.getvalue().splitlines()]
    assert lines == [lines[0]] and lines[0]["user_id"] == 7 and lines[0]["message"] == "hello"


# ---- assets/retry.py


def test_retry_succeeds_after_transient_errors():
    calls, sleeps = [], []

    @retry_mod.retry(on=(TimeoutError,), attempts=4, base_delay=1, max_delay=3, sleep=sleeps.append, rng=lambda: 1.0)
    def flaky():
        calls.append(1)
        if len(calls) < 4:
            raise TimeoutError
        return "ok"

    assert flaky() == "ok"
    assert sleeps == [1, 2, 3]  # capped exponential backoff


def test_retry_gives_up_and_chains():
    @retry_mod.retry(on=(ConnectionError,), attempts=2, sleep=lambda s: None)
    def down():
        raise ConnectionError("refused")

    with pytest.raises(retry_mod.RetryError) as excinfo:
        down()
    assert isinstance(excinfo.value.__cause__, ConnectionError)


def test_retry_does_not_catch_other_errors():
    @retry_mod.retry(on=(TimeoutError,), sleep=lambda s: None)
    def bad():
        raise ValueError("not transient")

    with pytest.raises(ValueError):
        bad()
    with pytest.raises(ValueError):
        retry_mod.retry(attempts=0)
