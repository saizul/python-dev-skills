import json

import pytest

from conftest import FIXTURES, load_script, run_script

SKILL = "dependency-hygiene"
DEP = "dep_check.py"
TRIAGE = "audit_triage.py"
dep = load_script(SKILL, DEP)
tri = load_script(SKILL, TRIAGE)
DIR = FIXTURES / SKILL
needs_toml = pytest.mark.skipif(dep._toml is None, reason="needs tomllib (3.11+) or tomli")


def app_findings():
    findings = []
    reqs = dep.read_requirements(DIR / "app" / "requirements.txt", findings)
    reqs += dep.read_requirements(DIR / "app" / "requirements-dev.txt", findings)
    return findings + dep.check(reqs), reqs


def pairs(findings):
    return {(f["check"], f["package"]) for f in findings}


def test_requirements_findings():
    findings, reqs = app_findings()
    found = pairs(findings)
    assert ("index.credentials", "") in found
    assert ("unpinned", "requests") in found
    assert ("range_only", "celery") in found
    assert ("vcs.unpinned", "internal-sdk") in found
    assert ("vcs.unpinned", "pinned-sdk") not in found
    assert ("duplicate", "django") in found  # Django and django normalize to one name
    assert ("conflict", "urllib3") in found  # ==1.26.18 vs >=2.0
    assert ("conflict", "httpx") in found  # >=0.27,<0.25
    assert ("hashes.partial", "") in found
    assert ("unpinned", "idna") not in found  # pinned in the -r include
    assert "idna" in {r.name for r in reqs}
    assert "local-plugin" not in {r.name for r in reqs}


def test_credentials_are_never_printed():
    r = run_script(SKILL, DEP, str(DIR / "app" / "requirements.txt"), "--json")
    assert "not-a-real-password" not in r.stdout and "deploy-user" not in r.stdout


def test_constraints_are_not_pin_checked_but_conflict_checked():
    findings, _ = app_findings()
    dev_unpinned = [f for f in findings if f["check"] == "unpinned" and "requirements-dev" in f["where"]]
    assert dev_unpinned == []


def test_requirements_in_is_only_checked_for_conflicts():
    findings = []
    reqs = dep.read_requirements(DIR / "app" / "requirements.in", findings)
    assert dep.check(reqs) == []


@needs_toml
def test_pyproject_and_uv_lock():
    reqs, name = dep.read_pyproject(DIR / "lib" / "pyproject.toml", "lib")
    locked = dep.read_uv_lock(DIR / "lib" / "uv.lock")
    found = pairs(dep.check(reqs, locked, name))
    assert name == "acme-lib"
    assert ("lib_pinned", "attrs") in found
    assert ("no_lower_bound", "rich") in found
    assert ("duplicate", "rich") in found
    assert ("upper_cap", "pydantic") in found
    assert ("lock.mismatch", "httpx") in found  # 0.25.2 locked, >=0.27 declared
    assert ("lock.missing", "ruff") in found
    assert ("lock.missing", "mypy") in found
    assert ("lock.multiple_versions", "numpy") in found
    assert ("lock.mismatch", "packaging") not in found  # 24.2 satisfies ~=24.0
    assert ("lock.missing", "pyyaml") not in found


@needs_toml
def test_app_mode_pins_project_dependencies():
    reqs, name = dep.read_pyproject(DIR / "lib" / "pyproject.toml", "app")
    found = pairs(dep.check(reqs))
    assert ("unpinned", "rich") in found and ("lib_pinned", "attrs") not in found


@pytest.mark.parametrize(
    ("version", "op", "spec", "ok"),
    [
        ("2.0", ">=", "2.0", True),
        ("2.0rc1", ">=", "2.0", False),
        ("2.0.post1", ">", "2.0", True),
        ("2.0.dev1", "<", "2.0a1", True),
        ("1.4.7", "==", "1.4.*", True),
        ("1.5.0", "==", "1.4.*", False),
        ("1.5.0", "!=", "1.4.*", True),
        ("2.2", "~=", "2.1", True),
        ("3.0", "~=", "2.1", False),
        ("1.4.9", "~=", "1.4.5", True),
        ("1.5.0", "~=", "1.4.5", False),
        ("1.0", "===", "1.0", True),
        ("10.0", ">", "9.9", True),
    ],
)
def test_satisfies(version, op, spec, ok):
    assert dep.satisfies(version, op, spec) is ok


def test_compatible_conflicts_are_not_reported():
    reqs = [
        dep.Req("a>=1.0", "x.txt", 1, "input", "x.in"),
        dep.Req("a<2", "y.txt", 1, "input", "y.in"),
        dep.Req("b==1.2", "x.txt", 2, "input", "x.in"),
        dep.Req("b>=1.0,!=1.1", "y.txt", 2, "input", "y.in"),
    ]
    assert dep.check(reqs) == []


def test_marker_requirements_are_not_conflicts():
    reqs = [
        dep.Req("a==1.0; python_version < '3.11'", "x.txt", 1, "app", "x.txt"),
        dep.Req("a==2.0; python_version >= '3.11'", "x.txt", 2, "app", "x.txt"),
    ]
    assert not [f for f in dep.check(reqs) if f["check"] in ("conflict", "duplicate")]


def test_dep_cli(tmp_path):
    r = run_script(SKILL, DEP, str(DIR / "app" / "requirements.txt"), str(DIR / "app" / "requirements-dev.txt"))
    assert r.returncode == 1 and "conflict" in r.stdout
    high = run_script(SKILL, DEP, str(DIR / "app" / "base.txt"), "--fail-on", "high")
    assert high.returncode == 0
    empty = tmp_path / "empty"
    empty.mkdir()
    assert run_script(SKILL, DEP, str(empty)).returncode == 2
    clean = tmp_path / "requirements.txt"
    clean.write_text("django==5.1.4\nrequests==2.32.3\n")
    ok = run_script(SKILL, DEP, str(tmp_path), "--json")
    assert ok.returncode == 0 and json.loads(ok.stdout)["requirements"] == 2


@needs_toml
def test_dep_cli_directory_with_lock():
    r = run_script(SKILL, DEP, str(DIR / "lib"), "--json")
    data = json.loads(r.stdout)
    assert r.returncode == 1
    assert any(f["check"] == "lock.mismatch" for f in data["findings"])
    ignored = run_script(SKILL, DEP, str(DIR / "lib"), "--fail-on", "high", "--ignore", "lock.mismatch")
    assert ignored.returncode == 0


# ---- pip-audit triage


def load_audit(name="audit.json"):
    return json.loads((DIR / name).read_text())


def test_triage_groups_and_fix_versions():
    r = tri.triage(load_audit(), {})
    assert r["vulnerable_packages"] == 4 and r["vulnerabilities"] == 5
    first = r["packages"][0]
    assert first["name"] == "jinja2" and first["fix_version"] == "3.1.5"  # fixes both advisories
    django = next(p for p in r["packages"] if p["name"] == "django")
    assert django["fix_version"] == "4.2.17" and not django["major_upgrade"]
    assert r["no_fix"] == [{"name": "oldlib", "ids": ["PYSEC-2099-2"]}]
    assert r["skipped"][0]["name"] == "my-internal"


def test_triage_ignores_by_id_or_alias():
    ignores, problems = tri.load_ignores(DIR / "ignore.txt", ["cve-2024-34064"])
    r = tri.triage(load_audit(), ignores)
    names = {p["name"] for p in r["packages"]}
    assert "oldlib" not in names and "requests" not in names
    jinja = next(p for p in r["packages"] if p["name"] == "jinja2")
    assert jinja["fix_version"] == "3.1.5" and len(jinja["advisories"]) == 1
    assert len(problems) == 1 and "GHSA-9WX4-H78V-VM56" in problems[0]


def test_triage_legacy_list_format():
    r = tri.triage(load_audit("audit-legacy.json"), {})
    assert r["packages"][0]["fix_version"] == "5.4"


def test_triage_major_upgrade_flag():
    data = {"dependencies": [{"name": "x", "version": "1.9", "vulns": [{"id": "A", "fix_versions": ["2.0"]}]}]}
    assert tri.triage(data, {})["packages"][0]["major_upgrade"] is True


def test_triage_rejects_other_json():
    with pytest.raises(ValueError):
        tri.triage({"dependencies": [{"version": "1"}]}, {})
    with pytest.raises(ValueError):
        tri.triage({"dependencies": "nope"}, {})


def test_triage_cli(tmp_path):
    r = run_script(SKILL, TRIAGE, str(DIR / "audit.json"))
    assert r.returncode == 1
    assert 'pip install "jinja2>=3.1.5"' in r.stdout and "no fixed release" in r.stdout
    data = json.loads(run_script(SKILL, TRIAGE, str(DIR / "audit.json"), "--json").stdout)
    assert data["vulnerabilities"] == 5
    clean = tmp_path / "clean.json"
    clean.write_text(json.dumps({"dependencies": [{"name": "a", "version": "1", "vulns": []}]}))
    assert run_script(SKILL, TRIAGE, str(clean)).returncode == 0
    stdin = run_script(SKILL, TRIAGE, "-", stdin=clean.read_text())
    assert stdin.returncode == 0
    bad = tmp_path / "bad.json"
    bad.write_text("{nope")
    assert run_script(SKILL, TRIAGE, str(bad)).returncode == 2
