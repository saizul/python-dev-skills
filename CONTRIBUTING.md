# Contributing to python-dev-skills

Thank you for helping! New checks, new skills, fixes, fixtures from real projects
(redacted) and clearer docs are all welcome.

- [Ways to contribute](#ways-to-contribute)
- [Good first issues](#good-first-issues)
- [Development setup](#development-setup)
- [Repository layout](#repository-layout)
- [Write a new skill](#write-a-new-skill)
- [Quality bar](#quality-bar)
- [Pull request process](#pull-request-process)

## Ways to contribute

| Size | Idea |
| --- | --- |
| 10 minutes | Fix a typo, clarify a workflow step, add a fix hint for a mypy/pyright error code |
| 30 minutes | Add a fixture that triggers a false positive or a missed finding |
| 1-2 hours | Add a check to an existing script (see below) |
| Half a day | Write a new skill from the template |

Comment on an issue before you start so nobody else picks the same one.

## Good first issues

Each of these is self-contained and touches one script and its test file.

1. **pyproject-packaging: `--classifiers-file`.** Accept a text file with the official trove
   list (from the `trove-classifiers` package) and report exact unknown classifiers.
2. **pyproject-packaging: optional-dependencies names.** Flag extras whose names are not
   normalized (PEP 685: lowercase, `-` only).
3. **typing-adoption: `--baseline`.** Compare two reports and print only new errors
   (file + code + message), for PR comments.
4. **typing-adoption: basedpyright output.** Add a fixture and make sure the parser
   handles basedpyright's extra fields and rule names.
5. **pytest-patterns: `random` without a seed.** Flag tests that call `random.*` or
   `uuid4()` and compare against literals.
6. **pytest-patterns: fixture scope smell.** Report `scope="session"` fixtures that return
   mutable objects (lists, dicts) built in the fixture.
7. **cli-design: `print` of JSON to stderr.** Detect `--json` output written with
   `file=sys.stderr` and suggest stdout.
8. **dependency-hygiene: `requirements.in` vs `.txt` drift.** Report packages listed in
   `requirements.in` that are missing from the compiled `requirements.txt`.
9. **dependency-hygiene: `[tool.uv] constraint-dependencies`.** Include them in the
   conflict check.
10. **performance-profiling: `--callers NAME`.** Print callers of a function from a pstats
    dump (pstats keeps them), with the time each caller accounts for.
11. **logging-and-errors: `logging.getLogger()` without a name** in library code (root logger).
12. **project-scaffold: `--docs mkdocs`.** Generate `mkdocs.yml` and `docs/index.md`.
13. **New skill: `async-patterns`** (see the roadmap in the README).

## Development setup

```bash
git clone https://github.com/saizul/python-dev-skills.git
cd python-dev-skills
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt

python tools/validate_skills.py   # SKILL.md frontmatter, sections, links, marketplace listing
ruff check . && ruff format --check .
pytest
```

Use Python 3.11+ for development (the TOML tests need `tomllib`). On older interpreters
those tests are skipped unless `tomli` is installed.

To try your changes in Claude Code, either copy a skill to `~/.claude/skills/` or add your
checkout as a local marketplace:

```bash
claude plugin marketplace add ./python-dev-skills
claude plugin install python-dev-skills@python-dev-skills
```

For Codex, copy the skill folder to `~/.agents/skills/`.

## Repository layout

```
.claude-plugin/
  marketplace.json      marketplace + plugin entry listing every skill
  plugin.json           plugin manifest (name, version, author)
skills/<name>/
  SKILL.md              frontmatter + workflow (the part agents read)
  scripts/*.py          standalone helpers, Python 3.8+ stdlib only
  references/*.md       detail loaded on demand
  assets/               files users copy (templates, setup modules)
templates/skill/        copy this to start a new skill
tests/
  test_<skill>.py       one test module per skill
  fixtures/<skill>/     inputs: pyproject files, checker output, smelly tests, audits
tools/validate_skills.py
```

## Write a new skill

1. Open a "New skill proposal" issue first so we can agree on scope.
2. Copy the template:
   ```bash
   cp -r templates/skill skills/my-skill
   mv skills/my-skill/scripts/your_script.py skills/my-skill/scripts/my_check.py
   ```
3. Edit `SKILL.md`:
   - `name` equals the folder name: lowercase letters, digits, single hyphens, max 64 chars.
   - `description` (max 1024 chars) says **what** it does with concrete keywords and **when**
     to use it, starting the second part with "Use when ...". This text decides whether
     the agent picks the skill, so list the phrases and error messages users actually type.
   - Required sections: `## When to use`, `## When not to use`, `## Workflow`, `## Output`.
   - Workflow steps are imperative and numbered, with exact commands, decision points and
     the point where the agent must ask before changing anything.
   - Keep it under 400 lines; move tables, snippets and long configs to `references/`.
4. Write the script: `argparse` with a useful `--help`, `--json` output, exit codes
   0 (ok) / 1 (findings) / 2 (error), read-only, no network, never print secret values.
   Parse code with `ast` instead of importing it.
5. Add `tests/test_my_skill.py` with fixtures in `tests/fixtures/my-skill/`. Cover a bad
   input, a clean input with no findings, edge cases and the CLI exit codes.
6. Add the skill to `.claude-plugin/marketplace.json` (`plugins[0].skills`), the README
   skills table, the table in `AGENTS.md`, the bug report dropdown and `CHANGELOG.md`
   under "Unreleased".
7. Run the validator, ruff and pytest.

## Quality bar

- **Grounded in real tools.** Error codes, config keys and command flags must match the
  current mypy, pyright, pytest, pip, uv and PyPI behaviour. Link the docs in references.
- **Safety first.** A skill must never tell the agent to publish, upgrade, delete or
  install without showing the change and getting confirmation.
- **Deterministic where it matters.** If a step is "parse this file and find X", write a
  script and test it instead of relying on the model reading a 3,000-line report.
- **Low false positives.** If a check is often wrong, make it `info` or drop it, and
  document known false positives in the skill's references.
- **Fake secrets only.** Fixtures use `example.com` and values that are obviously fake.

## Pull request process

1. Fork, create a branch, make focused commits.
2. Make sure CI passes locally (validator, ruff, pytest).
3. Fill in the pull request template.
4. A maintainer reviews within a few days. Small, focused pull requests are merged fastest.

By contributing you agree that your contributions are licensed under the MIT License.
