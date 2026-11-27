import json

import pytest

from conftest import FIXTURES, load_script, run_script

SKILL = "pyproject-packaging"
SCRIPT = "lint_pyproject.py"
mod = load_script(SKILL, SCRIPT)
DIR = FIXTURES / SKILL

pytestmark = pytest.mark.skipif(mod._toml is None, reason="needs tomllib (3.11+) or tomli")


def checks(findings, min_sev="info"):
    rank = mod.SEVERITIES.index(min_sev)
    return {f.check for f in findings if mod.SEVERITIES.index(f.severity) >= rank}


def lint_dir(name):
    data, directory = mod.load(DIR / name)
    return mod.lint_data(data, directory)


def test_bad_project_findings():
    findings = lint_dir("bad")
    found = checks(findings)
    for check in (
        "build-system.unpinned",
        "build-system.backend",
        "project.name",
        "project.version",
        "project.dynamic",
        "project.readme",
        "classifiers.license",
        "project.requires_python",
        "classifiers.python",
        "classifiers.duplicate",
        "classifiers.unknown",
        "entry_points.format",
        "entry_points.reserved",
        "dependencies.pinned",
    ):
        assert check in found, check
    messages = " ".join(f.message for f in findings)
    assert "colour" in messages and "upper cap" in messages
    assert "Programing Language" in messages and "Development Status" in messages


def test_good_project_is_clean():
    assert lint_dir("good") == []


def test_poetry_only_project():
    found = checks(lint_dir("poetry"))
    assert found == {"project.poetry_only"}


@pytest.mark.parametrize(
    ("data", "check", "severity"),
    [
        ({"project": {"name": "x", "version": "1.0"}}, "build-system.missing", "high"),
        ({"build-system": {"build-backend": "hatchling.build"}, "project": {}}, "build-system.requires", "high"),
        (
            {"build-system": {"requires": ["setuptools>=77"], "build-backend": "hatchling.build"}, "project": {}},
            "build-system.backend",
            "high",
        ),
        ({"build-system": {"requires": ["x>=1"], "build-backend": "x"}}, "project.missing", "high"),
        ({"project": {"name": "x", "license": {"text": "MIT"}}}, "project.license", "low"),
        ({"project": {"name": "x", "requires-python": "!=3.9"}}, "project.requires_python", "medium"),
        ({"project": {"name": "x", "requires-python": ">=3.8"}}, "project.requires_python", "info"),
        ({"project": {"name": "x", "dynamic": ["name"]}}, "project.dynamic", "high"),
        ({"project": {"name": "x", "gui-scripts": {"g": "pkg.gui"}}}, "entry_points.format", "high"),
        ({"project": {"name": "x", "classifiers": ["License :: OSI Approved"]}}, "classifiers.license", "low"),
    ],
)
def test_single_checks(data, check, severity):
    findings = [f for f in mod.lint_data(data) if f.check == check]
    assert findings and findings[0].severity == severity


def test_backend_with_backend_path_is_not_flagged():
    data = {"build-system": {"requires": [], "build-backend": "local_backend", "backend-path": ["."]}}
    data["build-system"]["requires"] = ["wheel>=0.40"]
    assert "build-system.backend" not in checks(mod.lint_data(data))


def test_url_requirement_counts_as_pinned():
    assert mod._has_version_spec("mybackend @ https://example.com/mybackend-1.0.tar.gz")
    assert not mod._has_version_spec("setuptools[core]")
    assert mod._has_version_spec("setuptools[core]>=77")


@pytest.mark.parametrize(
    ("spec", "expected"),
    [(">=3.10", (3, 10)), (">3.9", (3, 10)), ("~=3.11", (3, 11)), (">=3.8, <4", (3, 8)), ("<4", None)],
)
def test_min_python(spec, expected):
    assert mod._min_python(spec) == expected


def test_cli_exit_codes_and_json(tmp_path):
    bad = run_script(SKILL, SCRIPT, str(DIR / "bad"), "--json")
    assert bad.returncode == 1
    payload = json.loads(bad.stdout)
    assert payload["failing"] > 0 and payload["findings"][0]["severity"] == "high"
    good = run_script(SKILL, SCRIPT, str(DIR / "good" / "pyproject.toml"))
    assert good.returncode == 0 and "0 high" in good.stdout
    poetry = run_script(SKILL, SCRIPT, str(DIR / "poetry"))
    assert poetry.returncode == 0  # low finding is below the default --fail-on medium
    assert run_script(SKILL, SCRIPT, str(DIR / "poetry"), "--fail-on", "low").returncode == 1
    ignored = run_script(SKILL, SCRIPT, str(DIR / "poetry"), "--fail-on", "low", "--ignore", "project.poetry_only")
    assert ignored.returncode == 0
    broken = tmp_path / "pyproject.toml"
    broken.write_text("[project\nname=")
    r = run_script(SKILL, SCRIPT, str(broken))
    assert r.returncode == 2 and "invalid TOML" in r.stderr
    assert run_script(SKILL, SCRIPT, str(tmp_path / "missing")).returncode == 2


def test_no_toml_parser_is_reported(monkeypatch, tmp_path):
    monkeypatch.setattr(mod, "_toml", None)
    (tmp_path / "pyproject.toml").write_text("")
    with pytest.raises(RuntimeError, match="tomli"):
        mod.load(tmp_path)
    assert mod.main([str(tmp_path)]) == 2
