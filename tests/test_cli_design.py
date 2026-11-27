import json
import subprocess
import sys

import pytest

from conftest import FIXTURES, SKILLS, load_script, run_script

SKILL = "cli-design"
SCRIPT = "cli_audit.py"
mod = load_script(SKILL, SCRIPT)
DIR = FIXTURES / SKILL
TEMPLATE = SKILLS / SKILL / "assets" / "cli_template.py"
tpl = load_script(SKILL, "cli_template.py", folder="assets")


def rules(path):
    return {f["rule"] for f in mod.audit_source(path.read_text(), str(path))}


def test_bad_cli():
    found = rules(DIR / "bad_cli.py")
    assert {
        "exit-builtin",
        "os-exit",
        "exit-range",
        "error-stdout",
        "input-no-tty",
        "destructive-no-dry-run",
        "shell-true",
        "filetype",
        "no-version",
        "no-json",
        "no-description",
        "no-main-guard",
    } <= found


def test_good_click_cli_has_nothing_serious():
    findings = mod.audit_source((DIR / "good_click.py").read_text(), "good_click.py")
    assert [f for f in findings if f["severity"] in ("medium", "high")] == []
    assert "no-version" not in {f["rule"] for f in findings}


def test_template_passes_its_own_audit():
    findings = mod.audit_source(TEMPLATE.read_text(), str(TEMPLATE))
    assert findings == []


@pytest.mark.parametrize(
    ("source", "rule"),
    [
        ("import sys\nsys.exit(-1)\n", "exit-range"),
        ("import click\nclick.echo('Error: bad')\n", "error-stdout"),
        ("import sys\nargs = sys.argv[1:]\n", "no-framework"),
        ("x = (\n", "syntax"),
    ],
)
def test_single_rules(source, rule):
    assert rule in {f["rule"] for f in mod.audit_source(source)}


def test_error_to_stderr_is_fine():
    src = "import sys\nprint('error: bad', file=sys.stderr)\nimport click\nclick.echo('error: x', err=True)\n"
    assert "error-stdout" not in {f["rule"] for f in mod.audit_source(src)}


def test_cli_exit_codes(tmp_path):
    r = run_script(SKILL, SCRIPT, str(DIR / "bad_cli.py"), "--json")
    assert r.returncode == 1 and json.loads(r.stdout)["failing"] >= 5
    assert run_script(SKILL, SCRIPT, str(DIR / "good_click.py")).returncode == 0
    assert run_script(SKILL, SCRIPT, str(DIR)).returncode == 1  # directory scan
    assert run_script(SKILL, SCRIPT, str(tmp_path / "missing.py")).returncode == 2


# ---- the template itself behaves as documented


def run_template(*args, stdin=None):
    return subprocess.run(
        [sys.executable, str(TEMPLATE), *args], capture_output=True, text=True, input=stdin, check=False, timeout=60
    )


def test_template_count_json_and_exit_codes(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("x\nTODO one\nTODO two\n")
    r = run_template("count", "TODO", str(f), "--json")
    assert r.returncode == 0 and json.loads(r.stdout)["matches"] == [2, 3]
    assert run_template("count", "absent", str(f)).returncode == 1
    piped = run_template("count", "x", "-", stdin="x\ny\n")
    assert piped.returncode == 0 and "1 of 2 lines" in piped.stdout
    missing = run_template("count", "x", str(tmp_path / "nope.txt"))
    assert missing.returncode == 2 and missing.stdout == "" and "no such file" in missing.stderr
    assert run_template("bogus").returncode == 2
    v = run_template("--version")
    assert v.returncode == 0 and "0.1.0" in v.stdout


def test_template_clean_dry_run_and_yes(tmp_path):
    (tmp_path / "a.tmp").write_text("")
    (tmp_path / "keep.txt").write_text("")
    dry = run_template("clean", str(tmp_path), "--dry-run")
    assert dry.returncode == 0 and "would delete" in dry.stdout and (tmp_path / "a.tmp").exists()
    refused = run_template("clean", str(tmp_path), stdin="")
    assert refused.returncode == 2 and "--yes" in refused.stderr and (tmp_path / "a.tmp").exists()
    done = run_template("clean", str(tmp_path), "--yes", "--json")
    assert done.returncode == 0 and not (tmp_path / "a.tmp").exists() and (tmp_path / "keep.txt").exists()
    assert json.loads(done.stdout)["deleted"][0].endswith("a.tmp")


def test_template_main_in_process(capsys, tmp_path):
    f = tmp_path / "b.txt"
    f.write_text("hello\n")
    assert tpl.main(["count", "hello", str(f)]) == 0
    assert "1 of 1 lines" in capsys.readouterr().out
    assert tpl.main(["clean", str(tmp_path / "nope")]) == 2
    assert "not a directory" in capsys.readouterr().err
