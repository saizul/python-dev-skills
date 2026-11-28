import json

import pytest

from conftest import FIXTURES, load_script, run_script

SKILL = "pytest-patterns"
SCRIPT = "find_test_smells.py"
mod = load_script(SKILL, SCRIPT)
DIR = FIXTURES / SKILL


def scan(name):
    path = DIR / name
    return mod.scan_source(path.read_text(), str(path))


def by_test(findings):
    out = {}
    for f in findings:
        out.setdefault(f["test"], set()).add(f["rule"])
    return out


def test_smelly_file():
    found = by_test(scan("smelly_sample.py"))
    assert "sleep" in found["test_waits_for_worker"]
    assert "sleep" in found["test_waits_again"]  # from time import sleep
    assert {"print", "no-assert"} <= found["test_prints_and_never_asserts"]
    assert "broad-except" in found["test_swallows_failure"]
    assert "broad-except" in found["test_bare_except"]
    assert "always-true" in found["test_always_true"]
    assert "always-true" in found["test_string_assert"]
    assert found["test_compare_to_none_and_true"] == {"eq-singleton"}
    assert {"tmp-path", "environ-write"} <= found["test_tmp_and_env"]
    assert "return-value" in found["test_returns_value"]
    assert "unittest-assert" in found["test_unittest_assert_in_pytest_class"]
    assert "test_unittest_style_is_fine_here" not in found
    assert any(f["rule"] == "skip-no-reason" for f in scan("smelly_sample.py"))


def test_environ_writes_counted_individually():
    env = [f for f in scan("smelly_sample.py") if f["rule"] == "environ-write"]
    assert len(env) == 3  # assignment, update(), del


def test_clean_file_has_no_findings():
    assert scan("clean_sample.py") == []


@pytest.mark.parametrize(
    ("source", "rule"),
    [
        ("import asyncio\nasync def test_a():\n    await asyncio.sleep(1)\n    assert x\n", "sleep"),
        ("def test_a():\n    x = 1\n", "no-assert"),
        (
            "def test_a():\n    try:\n        f()\n    except BaseException:\n        raise\n    assert 1\n",
            "broad-except",
        ),
        ("import pytest\n@pytest.mark.skip()\ndef test_a():\n    assert 1\n", "skip-no-reason"),
        ("def test_a(p):\n    p.write('/tmp/out')\n    assert p\n", "tmp-path"),
        ("def test_a(:\n", "syntax"),
    ],
)
def test_single_rules(source, rule):
    assert rule in {f["rule"] for f in mod.scan_source(source)}


@pytest.mark.parametrize(
    "source",
    [
        "import pytest\ndef test_a():\n    with pytest.raises(ValueError):\n        int('x')\n",
        "def test_a(m):\n    m.assert_called_once()\n",
        "from pytest import raises\ndef test_a():\n    with raises(KeyError):\n        {}['x']\n",
        "def helper():\n    print('not a test')\n",
        "import pytest\n@pytest.fixture\ndef test_data():\n    return 1\n",
        "def test_a(snapshot):\n    snapshot.check(1)\n",
    ],
)
def test_no_false_positives(source):
    assert mod.scan_source(source) == []


def test_directory_scan_picks_test_files(tmp_path):
    (tmp_path / "test_one.py").write_text("def test_a():\n    print(1)\n    assert 1\n")
    (tmp_path / "two_test.py").write_text("def test_b():\n    assert 1\n")
    (tmp_path / "helper.py").write_text("def test_c():\n    pass\n")
    venv = tmp_path / ".venv" / "lib"
    venv.mkdir(parents=True)
    (venv / "test_vendored.py").write_text("def test_d():\n    pass\n")
    files = mod.iter_files([tmp_path])
    assert sorted(f.name for f in files) == ["test_one.py", "two_test.py"]


def test_cli(tmp_path):
    r = run_script(SKILL, SCRIPT, str(DIR / "smelly_sample.py"), "--json")
    assert r.returncode == 1
    data = json.loads(r.stdout)
    assert data["files"] == 1 and data["failing"] > 0
    clean = run_script(SKILL, SCRIPT, str(DIR / "clean_sample.py"))
    assert clean.returncode == 0 and "0 findings" in clean.stdout
    only_low = tmp_path / "test_low.py"
    only_low.write_text("def test_a():\n    print(1)\n    assert 1\n")
    assert run_script(SKILL, SCRIPT, str(only_low)).returncode == 0
    assert run_script(SKILL, SCRIPT, str(only_low), "--fail-on", "low").returncode == 1
    assert run_script(SKILL, SCRIPT, str(only_low), "--fail-on", "low", "--ignore", "print").returncode == 0
    assert run_script(SKILL, SCRIPT, str(tmp_path / "nope.py")).returncode == 2


def test_this_repository_tests_are_clean():
    from conftest import ROOT

    findings = []
    for f in mod.iter_files([ROOT / "tests"]):
        if "fixtures" not in f.parts:
            findings += mod.scan_source(f.read_text(), str(f))
    assert [f for f in findings if f["severity"] in ("medium", "high")] == []


def test_raises_broad_and_xfail_without_reason():
    src = """
import pytest

@pytest.mark.xfail
def test_known_bug():
    assert 1 == 2

@pytest.mark.xfail(reason="issue 42", strict=True)
def test_documented_bug():
    assert 1 == 2

@pytest.mark.xfail(True, "platform quirk")
def test_positional_reason():
    assert 1 == 2

def test_catches_anything():
    with pytest.raises(Exception):
        parse("x")

def test_tuple_with_base_exception():
    with pytest.raises((ValueError, BaseException)):
        parse("x")

def test_broad_but_matched():
    with pytest.raises(Exception, match="bad input"):
        parse("x")

def test_specific():
    with pytest.raises(ValueError):
        parse("x")
"""
    findings = mod.scan_source(src, "t.py")
    rules = by_test(findings)
    xfails = [f for f in findings if f["rule"] == "xfail-no-reason"]
    assert len(xfails) == 1
    assert xfails[0]["line"] == 4
    assert rules["test_catches_anything"] == {"raises-broad"}
    assert rules["test_tuple_with_base_exception"] == {"raises-broad"}
    assert "test_broad_but_matched" not in rules
    assert "test_specific" not in rules


def test_raises_broad_fails_default_threshold(tmp_path):
    f = tmp_path / "test_x.py"
    f.write_text("import pytest\n\ndef test_a():\n    with pytest.raises(Exception):\n        int('x')\n")
    result = run_script(SKILL, SCRIPT, str(f), "--json")
    assert result.returncode == 1
    data = json.loads(result.stdout)
    assert [x["rule"] for x in data["findings"]] == ["raises-broad"]
    assert run_script(SKILL, SCRIPT, str(f), "--ignore", "raises-broad").returncode == 0
