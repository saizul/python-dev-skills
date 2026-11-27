import cProfile
import json
import time

import pytest

from conftest import FIXTURES, load_script, run_script

SKILL = "performance-profiling"
SCRIPT = "profile_summary.py"
mod = load_script(SKILL, SCRIPT)
TEXT = FIXTURES / SKILL / "cprofile.txt"


def slow_lookup(n):
    items = list(range(n))
    return sum(1 for i in range(n) if (n - i) in items)


def fib(n):
    return n if n < 2 else fib(n - 1) + fib(n - 2)


def workload():
    slow_lookup(1500)
    fib(18)
    time.sleep(0.01)


@pytest.fixture(scope="module")
def prof_file(tmp_path_factory):
    path = tmp_path_factory.mktemp("prof") / "out.prof"
    pr = cProfile.Profile()
    pr.enable()
    workload()
    pr.disable()
    pr.dump_stats(str(path))
    return path


def test_text_output_parsing():
    prof = mod.load(str(TEXT))
    assert prof["calls"] == 12403512 and prof["primitive_calls"] == 12403001
    assert prof["total_time"] == pytest.approx(8.214)
    walk = next(r for r in prof["rows"] if "walk" in r["location"])
    assert walk["ncalls"] == 512 and walk["primitive"] == 1


def test_text_analysis_flags():
    a = mod.analyse(mod.load(str(TEXT)), include=["/app/src/"])
    assert a["by_tottime"][0]["location"].endswith("(find_customer)")
    kinds = {(f["kind"], f["location"].split(":")[0].rsplit("/", 1)[-1]) for f in a["flags"]}
    assert ("dominant", "match.py") in kinds
    assert any(f["kind"] == "call-heavy" and "lower" in f["location"] for f in a["flags"])
    assert any(f["kind"] == "recursion" and "walk" in f["location"] for f in a["flags"])
    assert not any(f["kind"] == "waiting" for f in a["flags"])  # sleep is only 6.6 %
    split = a["time_split"]
    assert split["project"] > 60 and "third-party" in split and "builtin" in split and "stdlib" in split
    assert all("<module>" not in r["location"] for r in a["by_cumtime"])


def test_categories():
    assert mod._category("{built-in method time.sleep}", []) == "builtin"
    assert mod._category("/x/site-packages/a.py:1(f)", []) == "third-party"
    assert mod._category("/usr/lib/python3.12/json/decoder.py:1(f)", []) == "stdlib"
    assert mod._category("<frozen importlib._bootstrap>:1(f)", []) == "stdlib"
    assert mod._category("/home/me/proj/a.py:1(f)", []) == "project"
    assert mod._category("/home/me/proj/a.py:1(f)", ["/other/"]) == "other"


def test_pstats_dump(prof_file):
    a = mod.analyse(mod.load(str(prof_file)), include=["test_performance_profiling"])
    names = [r["location"] for r in a["by_tottime"]]
    assert any("slow_lookup" in n or "<genexpr>" in n for n in names[:3])
    assert any(f["kind"] == "recursion" and "fib" in f["location"] for f in a["flags"])
    assert any("sleep" in r["location"] for r in a["by_tottime"])
    assert a["calls"] > 1000 and a["total_time"] > 0


def test_waiting_flag():
    prof = {
        "total_time": 2.0,
        "calls": 10,
        "primitive_calls": 10,
        "rows": [
            {"location": "{built-in method time.sleep}", "ncalls": 2, "primitive": 2, "tottime": 1.5, "cumtime": 1.5},
            {"location": "/app/a.py:1(main)", "ncalls": 1, "primitive": 1, "tottime": 0.5, "cumtime": 2.0},
        ],
    }
    assert any(f["kind"] == "waiting" for f in mod.analyse(prof)["flags"])


def test_import_flag():
    prof = {
        "total_time": 1.0,
        "calls": 10,
        "primitive_calls": 10,
        "rows": [
            {
                "location": "<frozen importlib._bootstrap>:1349(_find_and_load)",
                "ncalls": 50,
                "primitive": 1,
                "tottime": 0.1,
                "cumtime": 0.8,
            },
        ],
    }
    assert any(f["kind"] == "imports" for f in mod.analyse(prof)["flags"])


def test_cli(prof_file, tmp_path):
    r = run_script(SKILL, SCRIPT, str(TEXT), "--include", "/app/src/")
    assert r.returncode == 0 and "Top by own time" in r.stdout and "[dominant]" in r.stdout
    j = json.loads(run_script(SKILL, SCRIPT, str(prof_file), "--json", "--top", "3").stdout)
    assert len(j["by_tottime"]) == 3 and j["over_budget"] is False
    over = run_script(SKILL, SCRIPT, str(TEXT), "--budget", "1.0")
    assert over.returncode == 1 and "OVER" in over.stdout
    assert run_script(SKILL, SCRIPT, str(TEXT), "--budget", "10").returncode == 0
    junk = tmp_path / "junk.prof"
    junk.write_bytes(b"\x00\x01not a profile")
    assert run_script(SKILL, SCRIPT, str(junk)).returncode == 2
    text_junk = tmp_path / "junk.txt"
    text_junk.write_text("hello")
    assert run_script(SKILL, SCRIPT, str(text_junk)).returncode == 2
    assert run_script(SKILL, SCRIPT, str(tmp_path / "missing.prof")).returncode == 2
