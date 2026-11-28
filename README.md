# python-dev-skills

[![CI](https://github.com/saizul/python-dev-skills/actions/workflows/ci.yml/badge.svg)](https://github.com/saizul/python-dev-skills/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/saizul/python-dev-skills?sort=semver)](https://github.com/saizul/python-dev-skills/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Stars](https://img.shields.io/github/stars/saizul/python-dev-skills?style=social)](https://github.com/saizul/python-dev-skills/stargazers)

**Agent Skills that help Claude Code and Codex write and maintain modern Python projects - with tested scripts that read your pyproject.toml, lock files, test suite and profiler output instead of guessing.**

Eight skills for the work every Python project needs: packaging metadata that PyPI
accepts, a typing plan you can finish, tests that cannot silently pass, CLIs that behave
in pipes and CI, reproducible and patched dependencies, profiling that finds the real
bottleneck, logs and errors you can debug from, and a new-project generator that passes
its own checks on the first run.

- **Deterministic checks.** Every skill ships a standard-library-only script with text or
  JSON output and CI-friendly exit codes: linters, scanners, summarizers and a generator.
- **Safe by default.** Scripts are read-only (the generator is a dry run until `--write`),
  make no network calls, never import or execute the code they inspect (AST only), and
  never print secrets such as index-URL credentials.
- **Tested.** 150+ tests with realistic fixtures (broken `pyproject.toml` files, mypy and
  pyright output, smelly test suites, pip-audit reports, cProfile dumps), run on Python
  3.11-3.13 in CI.
- **Current Python.** PEP 621/639/735 metadata (`license = "MIT"`, `[dependency-groups]`),
  `uv.lock`, mypy 1.11+ JSON output, pytest 8, Python 3.10-3.14.

## Skills

| Skill | What it does | Try asking |
| --- | --- | --- |
| [pyproject-packaging](skills/pyproject-packaging/SKILL.md) | Backends, version sources, SPDX licenses, classifiers, entry points, build and publish; lints `pyproject.toml` for a missing/unpinned build-system, bad classifiers, broken entry points, no `requires-python` | "Review my pyproject.toml before I publish to PyPI" |
| [typing-adoption](skills/typing-adoption/SKILL.md) | Gradual mypy/pyright plan, per-module strictness, stubs, typing patterns; summarizes checker output by error code, file and directory with a `--max-errors` ratchet | "mypy prints 1,400 errors - where do we start?" |
| [pytest-patterns](skills/pytest-patterns/SKILL.md) | Fixtures, parametrize, `tmp_path`, `monkeypatch`, markers, mocking, flaky tests; scanner for sleeps, prints, missing asserts, broad except, `pytest.raises(Exception)`, always-true asserts, env leaks | "Clean up our test suite, some tests can never fail" |
| [cli-design](skills/cli-design/SKILL.md) | argparse/click/typer, exit codes, `--json`, stdout vs stderr, `--dry-run`/`--yes`; copy-ready argparse template and an audit script | "Build a CLI for this script that works in cron and CI" |
| [dependency-hygiene](skills/dependency-hygiene/SKILL.md) | Ranges vs pins, uv/pip-tools workflows, hashes; checks requirements files, `[project]` deps and `uv.lock` for unpinned, duplicate and conflicting specifiers; triages pip-audit JSON | "pip-audit found 6 vulnerabilities, what do I upgrade?" |
| [performance-profiling](skills/performance-profiling/SKILL.md) | Measure-first workflow, cProfile/pstats, py-spy, tracemalloc, import time; summarizes a pstats dump or cProfile text with hotspot, call-count, recursion and I/O-wait flags | "This import job takes 8 minutes, profile it" |
| [logging-and-errors](skills/logging-and-errors/SKILL.md) | Per-module loggers, JSON logging, exception chaining, retries with backoff and jitter; stdlib JSON formatter, retry decorator and an audit for swallowed errors and lost tracebacks | "Add structured logging and stop swallowing errors" |
| [project-scaffold](skills/project-scaffold/SKILL.md) | Generates a src-layout package with pyproject, tests, ruff, strict mypy, optional CLI and GitHub Actions CI; dry run first, never overwrites | "Start a new Python library called acme-report with a CLI" |

## Install

### Claude Code: plugin marketplace (recommended)

```text
/plugin marketplace add saizul/python-dev-skills
/plugin install python-dev-skills@python-dev-skills
```

Or from your shell:

```bash
claude plugin marketplace add saizul/python-dev-skills
claude plugin install python-dev-skills@python-dev-skills
```

Plugin skills are namespaced, e.g. `/python-dev-skills:pytest-patterns`. Claude also picks
them up automatically when your request matches a skill's description. Update later with
`/plugin marketplace update python-dev-skills`.

### Claude Code: copy the skills

```bash
git clone https://github.com/saizul/python-dev-skills.git
# all projects (personal skills)
mkdir -p ~/.claude/skills && cp -r python-dev-skills/skills/* ~/.claude/skills/
# or just one project
mkdir -p .claude/skills && cp -r python-dev-skills/skills/pytest-patterns .claude/skills/
```

Each release also has one zip per skill and an all-skills zip under
[Releases](https://github.com/saizul/python-dev-skills/releases).

### Codex CLI

Codex reads skills from `~/.agents/skills` (all repositories) and `.agents/skills` in a
repository (from the current directory up to the repository root):

```bash
git clone https://github.com/saizul/python-dev-skills.git
mkdir -p ~/.agents/skills && cp -r python-dev-skills/skills/* ~/.agents/skills/
# or per repository
mkdir -p .agents/skills && cp -r python-dev-skills/skills/dependency-hygiene .agents/skills/
```

Codex also ships a `$skill-installer` skill that can install skills from a GitHub
repository; ask it to install from `saizul/python-dev-skills`. Skill locations and the
installer are described in the [Codex skills documentation](https://developers.openai.com/codex/skills);
check it if your Codex version behaves differently. [AGENTS.md](AGENTS.md) explains how
Codex and other agents should use these skills.

### Any other agent

The skills follow the open [Agent Skills format](https://agentskills.io/specification):
a folder with `SKILL.md` (YAML frontmatter + instructions), `scripts/`, `references/` and
`assets/`. Point your agent at the folder, or run the scripts yourself; every script has `--help`.

## Usage examples

```text
> Get this package ready for PyPI.
  (Runs lint_pyproject.py: License :: classifier next to license = "MIT", setuptools in
   build-system without a version, a console script pointing at "pkg/cli.py". Proposes a
   diff, then python -m build && twine check dist/*.)

> CI says ResolutionImpossible after I added the dev requirements.
  (dep_check.py: urllib3==1.26.18 in requirements.txt vs urllib3>=2.0 in
   requirements-dev.txt, plus an index URL with an embedded token - rotate it.)

> Our nightly import got slow. Here is out.prof.
  (profile_summary.py: 64 % own time in find_customer, 12 million str.lower calls ->
   build a dict once; before/after timing reported.)
```

Run the scripts directly too:

```bash
python3 skills/pyproject-packaging/scripts/lint_pyproject.py . --fail-on medium
mypy src/ | python3 skills/typing-adoption/scripts/type_report.py - --max-errors 850
python3 skills/pytest-patterns/scripts/find_test_smells.py tests/ --json
python3 skills/cli-design/scripts/cli_audit.py src/mypkg/cli.py
python3 skills/dependency-hygiene/scripts/dep_check.py .
pip-audit -f json -o audit.json && python3 skills/dependency-hygiene/scripts/audit_triage.py audit.json
python -m cProfile -o out.prof app.py && python3 skills/performance-profiling/scripts/profile_summary.py out.prof
python3 skills/logging-and-errors/scripts/log_error_audit.py src/
python3 skills/project-scaffold/scripts/scaffold.py acme-report --cli            # dry run, add --write
```

Scripts run on Python 3.8+ with no dependencies. Reading `pyproject.toml` and `uv.lock`
needs Python 3.11+ (`tomllib`) or the `tomli` package; without either those scripts say
so and exit 2, while requirements files, checker output and profiles still work.

## How skills work

At startup the agent loads only each skill's `name` and `description` (about 100 tokens
each). When your request matches a description, it reads that skill's `SKILL.md`: the
workflow, decision points and safety rules. Longer material lives in `references/` and is
read only when a step needs it; `assets/` holds files to copy (a CLI template, a JSON
logging setup, a retry decorator). Scripts run as normal commands, so their output is
exact and repeatable.

```
skills/<skill-name>/
  SKILL.md          frontmatter (name, description) + workflow
  scripts/          standalone Python 3 helpers (stdlib only, --help, --json)
  references/       checklists, patterns, configuration snippets
  assets/           files to copy into your project
```

## FAQ

**Do the scripts run my code?**
No. Test, CLI and logging audits parse source with `ast`; nothing is imported or executed.
The profile summarizer reads a dump you created. The scaffold generator only writes files
after `--write`, and never overwrites without `--force`.

**Do they need the network?**
No. Even the vulnerability triage works on a saved `pip-audit` JSON report; you run
pip-audit yourself.

**Poetry, PDM, Hatch or uv?**
The packaging and dependency skills read standard `[project]` metadata, `[dependency-groups]`
and `uv.lock`. Poetry 2 projects with `[project]` work; `poetry.lock` itself is not parsed.

**mypy or pyright?**
Both: `type_report.py` reads mypy text and JSON output and pyright text and `--outputjson`.

**Can I use the checks in CI?**
Yes. Every checker exits 1 on findings at or above `--fail-on` (or over `--max-errors` /
`--budget`) and supports `--json`.

## Roadmap

Ideas for new skills (great first contributions; see [CONTRIBUTING.md](CONTRIBUTING.md)):

- `async-patterns` - asyncio TaskGroup, cancellation, timeouts, blocking-call detection
- `python-upgrade` - move a codebase to a newer Python: deprecations, pyupgrade/ruff UP rules, CI matrix
- `docs-and-docstrings` - docstring style checks, MkDocs/Sphinx setup, doctest
- `release-automation` - versioning, changelog, trusted publishing to PyPI
- `security-review-python` - pickle/yaml/subprocess/eval patterns, bandit-style AST checks
- `data-validation` - pydantic/attrs/dataclasses at boundaries, settings management
- `coverage-gaps` - read coverage.py JSON and point to untested branches that matter
- `monorepo-workspaces` - uv workspaces, shared tooling, per-package CI

## Contributing

Contributions are welcome: new checks, new skills, fixtures from real projects (redacted),
fixes and better docs. Read [CONTRIBUTING.md](CONTRIBUTING.md) for the skill template, the
quality bar and how to run the validator and tests:

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python tools/validate_skills.py && ruff check . && ruff format --check . && pytest
```

Please follow the [Code of Conduct](CODE_OF_CONDUCT.md) and report security issues
privately as described in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE) (c) Saizul Amin
