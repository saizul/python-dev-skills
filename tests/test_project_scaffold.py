import json
import os
import shutil
import subprocess
import sys

import pytest

from conftest import load_script, run_script

SKILL = "project-scaffold"
SCRIPT = "scaffold.py"
mod = load_script(SKILL, SCRIPT)
lint = load_script("pyproject-packaging", "lint_pyproject.py")
smells = load_script("pytest-patterns", "find_test_smells.py")
audit = load_script("cli-design", "cli_audit.py")


def generate(tmp_path, *args):
    r = run_script(SKILL, SCRIPT, *args, "--dir", str(tmp_path), "--write")
    assert r.returncode == 0, r.stderr
    return r


def test_dry_run_writes_nothing(tmp_path):
    r = run_script(SKILL, SCRIPT, "acme-report", "--dir", str(tmp_path), "--cli")
    assert r.returncode == 0 and "would create" in r.stdout and "dry run" in r.stdout
    assert list(tmp_path.iterdir()) == []


def test_file_list(tmp_path):
    r = run_script(SKILL, SCRIPT, "acme-report", "--dir", str(tmp_path), "--cli", "--json")
    files = set(json.loads(r.stdout)["files"])
    assert {
        "pyproject.toml",
        "src/acme_report/__init__.py",
        "src/acme_report/cli.py",
        "src/acme_report/__main__.py",
        "src/acme_report/py.typed",
        "tests/test_core.py",
        "tests/test_cli.py",
        ".github/workflows/ci.yml",
        "LICENSE",
    } <= files
    r = run_script(SKILL, SCRIPT, "acme", "--dir", str(tmp_path), "--no-ci", "--license", "Apache-2.0", "--json")
    files = set(json.loads(r.stdout)["files"])
    assert "LICENSE" not in files and ".github/workflows/ci.yml" not in files and "src/acme/cli.py" not in files


@pytest.mark.skipif(lint._toml is None, reason="needs tomllib (3.11+) or tomli")
@pytest.mark.parametrize("backend", ["hatchling", "setuptools", "uv_build"])
def test_generated_pyproject_lints_clean(tmp_path, backend):
    generate(tmp_path, "acme.report", "--cli", "--backend", backend, "--python", "3.11", "--description", 'Say "hi"')
    root = tmp_path / "acme.report"
    data, directory = lint.load(root)
    assert lint.lint_data(data, directory) == []
    assert data["project"]["scripts"] == {"acme.report": "acme_report.cli:main"}
    assert data["project"]["requires-python"] == ">=3.11"
    assert "Programming Language :: Python :: 3.10" not in data["project"]["classifiers"]
    assert data["project"]["license"] == "MIT"


def test_generated_tests_pass_and_are_clean(tmp_path):
    generate(tmp_path, "acme-report", "--cli", "--author", "Test Author")
    root = tmp_path / "acme-report"
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST")}
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
        env=env,
        timeout=120,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "6 passed" in r.stdout
    for f in smells.iter_files([root / "tests"]):
        assert smells.scan_source(f.read_text(), str(f)) == []
    cli = root / "src" / "acme_report" / "cli.py"
    assert [f for f in audit.audit_source(cli.read_text(), str(cli)) if f["severity"] != "info"] == []
    assert "Test Author" in (root / "LICENSE").read_text()


@pytest.mark.skipif(shutil.which("ruff") is None, reason="ruff not installed")
def test_generated_project_passes_ruff(tmp_path):
    generate(tmp_path, "acme-report", "--cli", "--description", "It's a tool")
    root = tmp_path / "acme-report"
    for cmd in (["ruff", "check", "--no-cache", "."], ["ruff", "format", "--check", "--no-cache", "."]):
        r = subprocess.run(cmd, cwd=root, capture_output=True, text=True, check=False, timeout=120)
        assert r.returncode == 0, r.stdout + r.stderr


def test_ci_matrix_follows_minimum(tmp_path):
    generate(tmp_path, "acme", "--python", "3.12")
    ci = (tmp_path / "acme" / ".github" / "workflows" / "ci.yml").read_text()
    assert '"3.12"' in ci and '"3.11"' not in ci and f'"3.{mod.LATEST_PYTHON_MINOR}"' in ci
    assert "${{ matrix.python-version }}" in ci


def test_refuses_to_overwrite(tmp_path):
    generate(tmp_path, "acme")
    target = tmp_path / "acme" / "README.md"
    target.write_text("mine")
    r = run_script(SKILL, SCRIPT, "acme", "--dir", str(tmp_path), "--write")
    assert r.returncode == 1 and "--force" in r.stderr and target.read_text() == "mine"
    r = run_script(SKILL, SCRIPT, "acme", "--dir", str(tmp_path), "--write", "--force")
    assert r.returncode == 0 and target.read_text() != "mine"


@pytest.mark.parametrize(
    "args",
    [
        ["-bad-"],
        ["ok", "--package", "class"],
        ["ok", "--package", "has-dash"],
        ["ok", "--python", "2.7"],
        ["ok", "--python", "3.99"],
    ],
)
def test_invalid_arguments(tmp_path, args):
    r = run_script(SKILL, SCRIPT, *args, "--dir", str(tmp_path))
    assert r.returncode == 2 and "error:" in r.stderr


def test_import_name():
    assert mod.import_name("Acme.Report-Tool") == "acme_report_tool"
