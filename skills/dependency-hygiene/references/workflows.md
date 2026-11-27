# Lock workflows

## uv (projects with pyproject.toml)

```bash
uv add "httpx>=0.27"            # writes pyproject.toml and uv.lock
uv add --group dev pytest ruff  # [dependency-groups]
uv lock --upgrade-package httpx # targeted upgrade
uv lock --upgrade               # everything (separate PR)
uv sync --locked                # CI: fails if uv.lock is stale
uv tree --outdated
uv export --format requirements-txt --no-hashes > requirements.txt   # for tools that need it
```

Commit `uv.lock`. Libraries commit it too (for reproducible CI), but users never see it.

## pip-tools / uv pip compile (requirements files)

```
requirements.in        # direct deps with ranges: django>=5.1,<5.3
requirements-dev.in    # -c requirements.txt  then pytest, ruff
```

```bash
pip-compile --generate-hashes requirements.in            # -> requirements.txt (pins + hashes)
pip-compile --upgrade-package django requirements.in
uv pip compile requirements.in -o requirements.txt --generate-hashes
pip-sync requirements.txt requirements-dev.txt           # or: uv pip sync
```

The `-c requirements.txt` line in the dev input keeps dev tools on the same versions as production.

## Plain pip with constraints

```bash
pip install -r requirements.in -c constraints.txt
```

`constraints.txt` only restricts versions; it never adds packages. Good for pinning
transitive dependencies in a monorepo.

## Hash-checking mode

With `--require-hashes` (or once any line has `--hash`), every requirement including
transitive ones needs a hash. Generate them; never add hashes by hand.

## Libraries

- `[project] dependencies`: lower bounds of the oldest version you test (`>=2.28`).
- Test the minimums in CI: `uv pip install --resolution lowest-direct -e .`.
- Upper caps only for a release you know breaks you, and remove them quickly.
- Never `==`.

## Dependabot / Renovate

```yaml
# .github/dependabot.yml
version: 2
updates:
  - package-ecosystem: pip        # reads requirements*.txt, pyproject.toml, uv.lock
    directory: /
    schedule: { interval: weekly }
    groups:
      dev-tools: { dependency-type: development }
```

## Vulnerability triage

1. `pip-audit -f json -o audit.json` in the environment that is deployed (or `-r` the lock).
2. `python3 audit_triage.py audit.json`.
3. Upgrade to the reported minimum; run tests; ship.
4. No fix: check exploitability (is the affected function used?), mitigate, record the
   decision in the ignore file with a reason and a review date.
