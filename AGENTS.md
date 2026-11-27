# AGENTS.md

Guidance for Codex CLI and other coding agents that use or work on this repository.

## Using the skills

The skills live in `skills/<name>/SKILL.md` and follow the Agent Skills format. Codex
discovers them when they are copied to `~/.agents/skills/` or `.agents/skills/` (see
README "Install"). If you are reading this file inside the repository instead:

1. Pick the skill whose `description` matches the user's request:

   | Request is about | Skill |
   | --- | --- |
   | `pyproject.toml`, build backends, versions, classifiers, publishing to PyPI | `pyproject-packaging` |
   | adding type hints, mypy/pyright errors, strict mode | `typing-adoption` |
   | writing or reviewing tests, fixtures, flaky or slow tests | `pytest-patterns` |
   | command-line tools, argparse/click/typer, exit codes, `--json` | `cli-design` |
   | requirements, lock files, pinning, conflicts, pip-audit | `dependency-hygiene` |
   | slow code, cProfile output, memory, startup time | `performance-profiling` |
   | logging setup, JSON logs, exceptions, retries | `logging-and-errors` |
   | creating a new package or CLI project | `project-scaffold` |

2. Read that `SKILL.md` completely and follow its Workflow section in order.
3. Paths such as `scripts/x.py`, `references/y.md` and `assets/z.py` are relative to the
   skill folder. `${CLAUDE_SKILL_DIR}` in the text means that folder; Codex does not expand it.
4. Read files in `references/` only when a workflow step points to them.

## Safety rules (apply to every skill)

- The scripts are read-only, offline and never import or run the code they inspect.
  `scaffold.py` writes only with `--write` and never overwrites without `--force`.
- Show proposed edits to `pyproject.toml`, lock files, tests or source as a diff and wait
  for confirmation before applying them. Do not upgrade unrelated dependencies.
- Do not run `pip install`, `uv lock --upgrade`, `pip-audit` (network), publishing
  commands or anything with elevated privileges (`sudo py-spy`) without the user's go-ahead.
- Never print, paste or commit secrets: index-URL credentials, PyPI tokens, `.pypirc`,
  `.env` contents. When one is found in a file, tell the user to rotate it.
- Do not add `# type: ignore`, `except Exception: pass` or `pytest.mark.skip` just to make a
  check pass; each needs a specific code or reason that the user agrees with.

## Working on this repository

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python tools/validate_skills.py   # frontmatter, sections, links, marketplace listing
ruff check . && ruff format --check .
pytest
```

- Scripts: Python 3.8+ standard library only, `#!/usr/bin/env python3`, `argparse` with
  `--help`, `--json` where output is structured, exit 0/1/2 (ok / findings / error).
  Use `tomllib` with a `tomli` fallback and exit 2 with a clear message when neither exists.
- Scripts must stay standalone (one file each, no shared module) so a single skill folder
  can be copied on its own.
- Every script needs tests in `tests/test_<skill_with_underscores>.py`; fixtures go in
  `tests/fixtures/<skill>/` (excluded from ruff and from pytest collection). Use
  `example.com` and obviously fake secrets.
- Keep each `SKILL.md` under 400 lines; move detail to `references/`.
- A new skill must be added to `.claude-plugin/marketplace.json` (`plugins[0].skills`), the
  README table, the table above and `CHANGELOG.md`. The validator enforces the manifest.
