---
name: dependency-hygiene
description: Keep Python dependencies reproducible, minimal and patched - ranges in pyproject.toml for libraries vs pinned lock files for applications, requirements.in to requirements.txt with pip-compile or uv pip compile, uv.lock, constraints files, dependency groups, hash-checking mode, VCS pins, removing unused packages and triaging vulnerabilities. Includes a checker for requirements*.txt (with -r/-c includes), pyproject.toml dependencies, optional-dependencies and [dependency-groups], and uv.lock that reports unpinned, exactly pinned library, duplicate and conflicting specifiers, VCS requirements without a commit, credentials in index URLs, partial --hash use and a stale uv.lock; plus a pip-audit JSON triage script that groups advisories by package and computes the minimum fixed version. Use when the user asks to clean up, pin, upgrade or audit dependencies, sees ResolutionImpossible or "conflicting dependencies", gets a pip-audit/Dependabot alert, or sets up requirements or lock files.
license: MIT
compatibility: Python 3.8+ standard library only; pyproject.toml and uv.lock need Python 3.11+ (tomllib) or tomli. Offline; pip-audit itself is run by the user.
metadata:
  author: Saizul Amin
  version: "0.1.0"
---

# Dependency hygiene

Declared dependencies say what the code needs; a lock says exactly what gets installed.
Libraries publish ranges, applications deploy pins, and both get audited.

Paths below are relative to this skill's folder (in Claude Code: `${CLAUDE_SKILL_DIR}`).

## When to use

- Reviewing or cleaning up `requirements*.txt`, `pyproject.toml` dependencies, `uv.lock`
- Resolver errors (`ResolutionImpossible`, "conflicting dependencies")
- Setting up pinning for an app or CI, moving from `pip freeze` to a lock workflow
- Vulnerability alerts from pip-audit, Dependabot or a security scanner

## When not to use

- Packaging metadata other than dependencies: `pyproject-packaging`
- Poetry projects that only have `poetry.lock`: use `poetry check --lock` and
  `poetry show --outdated`; the checker reads `[project]` metadata but not `poetry.lock`
- Non-Python dependencies (system packages, Docker base images)

## Workflow

1. **Classify the project.** Library (installed by others; ranges) or application/service
   (deployed; pins + lock). Find the files: `requirements*.txt`, `requirements/*.in`,
   `pyproject.toml`, `uv.lock`, `poetry.lock`, `constraints.txt`.
2. **Check declarations (read-only).**
   ```bash
   python3 scripts/dep_check.py .                          # discovers files in the directory
   python3 scripts/dep_check.py requirements.txt requirements-dev.txt
   python3 scripts/dep_check.py . --mode app --json        # [project] deps are an app's pins
   python3 scripts/dep_check.py . --fail-on high --ignore range_only
   ```
   `--mode auto` (default) treats `[project]` dependencies as library rules and
   `requirements*.txt` as application rules. Checks: [references/checks.md](references/checks.md).
3. **Fix in this order.**
   1. `index.credentials`: tell the user to rotate the credential now; it is in git history.
   2. `conflict`, `lock.mismatch`: installs fail or CI (`uv sync --locked`) breaks.
   3. `vcs.unpinned`, `unpinned`, `hashes.partial`: non-reproducible installs.
   4. `lib_pinned`, `duplicate`, `no_lower_bound`, `range_only`, `upper_cap`.
4. **Set up the right workflow** (recipes in [references/workflows.md](references/workflows.md)):
   - uv: `uv add`, `uv lock`, `uv sync --locked` in CI.
   - pip-tools: ranges in `requirements.in`, `pip-compile --generate-hashes` to `requirements.txt`.
   - Plain pip: `-c constraints.txt` with pins, never a hand-edited `pip freeze` dump.
5. **Audit for vulnerabilities.** The user runs pip-audit (it queries PyPI/OSV over the network):
   ```bash
   pip-audit -r requirements.txt -f json -o audit.json     # or in the active venv: pip-audit -f json -o audit.json
   python3 scripts/audit_triage.py audit.json
   python3 scripts/audit_triage.py audit.json --ignore-file .pip-audit-ignore --json
   ```
   Exit 1 while unignored advisories remain. The ignore file holds one id per line with
   a `# reason`; entries without a reason are reported. Upgrade the smallest version that
   fixes every advisory; flag major upgrades for changelog review; for "no fix" items
   check whether the vulnerable code path is used and record the decision.
6. **Remove what is unused.** Compare declared packages with imports (`deptry .` if the
   user has it, otherwise grep imports) and drop leftovers in a separate change.
7. **Propose changes as a diff**, regenerate the lock with the project's tool, run the
   tests, and re-run both scripts. Do not upgrade unrelated packages in the same change.

## Output

```
Dependency review (application, uv)

HIGH   conflict urllib3: urllib3==1.26.18 (requirements.txt:14) vs >=2.0 (requirements-dev.txt:3)
HIGH   lock.mismatch httpx: uv.lock has 0.25.2, pyproject wants >=0.27 -> uv lock
MEDIUM vcs.unpinned internal-sdk: git+https://...@main -> pin a commit sha
Audit: 3 advisories in 2 packages
  jinja2 3.1.3 -> >=3.1.6 (GHSA-..., CVE-...)   uv lock --upgrade-package jinja2
  requests 2.31.0 -> >=2.32.4
Plan: 1 PR for pins/conflicts, 1 PR for security upgrades; tests pass on both.
```
