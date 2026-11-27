import json

import pytest

from conftest import FIXTURES, load_script, run_script

SKILL = "typing-adoption"
SCRIPT = "type_report.py"
mod = load_script(SKILL, SCRIPT)
DIR = FIXTURES / SKILL


def parse(name):
    return mod.parse((DIR / name).read_text())


def test_mypy_text():
    fmt, diags = parse("mypy.txt")
    assert fmt == "mypy-text"
    s = mod.summarize(diags)
    assert s["errors"] == 7 and s["warnings"] == 1 and s["notes"] == 2
    assert s["by_code"][0] == {"code": "no-untyped-def", "count": 2, "hint": mod.HINTS["no-untyped-def"]}
    assert s["by_file"][0] == {"file": "src/acme/billing.py", "count": 3}
    assert {"directory": "src/acme", "count": 5} in s["by_directory"]
    assert s["stale_ignores"] == 1


def test_mypy_column_numbers_are_parsed():
    _, diags = parse("mypy.txt")
    arg = [d for d in diags if d["code"] == "arg-type"]
    assert arg and arg[0]["line"] == 41


def test_mypy_json_lines():
    fmt, diags = parse("mypy.jsonl")
    assert fmt == "mypy-json"
    s = mod.summarize(diags)
    assert s["errors"] == 3 and s["notes"] == 1
    assert {c["code"] for c in s["by_code"]} == {"no-untyped-def", "union-attr", "import-untyped"}


def test_pyright_json():
    fmt, diags = parse("pyright.json")
    assert fmt == "pyright-json"
    s = mod.summarize(diags)
    assert s["errors"] == 2 and s["warnings"] == 1 and s["notes"] == 1
    assert diags[0]["line"] == 30  # 0-based range converted to 1-based
    assert s["by_file"] == [{"file": "/work/src/acme/billing.py", "count": 2}]


@pytest.mark.parametrize("name", ["pyright.txt", "pyright-old.txt"])
def test_pyright_text(name):
    fmt, diags = parse(name)
    assert fmt == "pyright-text"
    s = mod.summarize(diags)
    assert s["errors"] == 2
    codes = {c["code"] for c in s["by_code"]}
    assert "reportOptionalMemberAccess" in codes
    assert "(none)" not in codes  # rule on a continuation line is attached


def test_empty_and_success_output():
    assert mod.parse("Success: no issues found in 12 source files\n") == ("empty", [])
    assert mod.parse("") == ("empty", [])
    assert mod.parse("0 errors, 0 warnings, 0 informations \n") == ("empty", [])


def test_garbage_raises():
    with pytest.raises(ValueError):
        mod.parse("hello world\nthis is not checker output\n")


def test_clean_files(tmp_path):
    src = tmp_path / "src"
    (src / "acme").mkdir(parents=True)
    for name in ("billing.py", "clean.py"):
        (src / "acme" / name).write_text("")
    report = tmp_path / "mypy.txt"
    report.write_text(f"{src}/acme/billing.py:1: error: Bad  [misc]\n")
    r = run_script(SKILL, SCRIPT, str(report), "--source", str(src), "--json")
    data = json.loads(r.stdout)
    assert data["clean_files"] == [str(src / "acme" / "clean.py")]


def test_cli_budget_and_stdin():
    text = (DIR / "mypy.txt").read_text()
    over = run_script(SKILL, SCRIPT, "-", "--max-errors", "5", stdin=text)
    assert over.returncode == 1 and "OVER budget" in over.stdout
    within = run_script(SKILL, SCRIPT, "-", "--max-errors", "7", stdin=text)
    assert within.returncode == 0 and "within budget" in within.stdout
    plain = run_script(SKILL, SCRIPT, str(DIR / "pyright.json"), "--json", "--top", "1")
    data = json.loads(plain.stdout)
    assert plain.returncode == 0 and data["format"] == "pyright-json" and len(data["by_code"]) == 1


def test_cli_errors(tmp_path):
    bad = tmp_path / "x.txt"
    bad.write_text("nothing useful here\n")
    assert run_script(SKILL, SCRIPT, str(bad)).returncode == 2
    assert run_script(SKILL, SCRIPT, str(tmp_path / "missing.txt")).returncode == 2
