---
name: cli-design
description: Design and review Python command-line tools with argparse, click or typer - command and subcommand structure, flags vs arguments, --help text with examples, --version, --json machine-readable output, stdout for data and stderr for diagnostics, stdin via "-", exit codes (0 ok, 1 failure, 2 usage, 130 interrupted), --dry-run and --yes for destructive actions, -v/-q logging, config precedence (flags > env > config file > defaults), TTY detection and console-script entry points. Ships a copy-ready argparse template and an AST audit script that flags exit()/os._exit, out-of-range exit codes, errors printed to stdout, missing --version or --json, input() prompts that hang in CI, destructive commands without --dry-run and shell=True. Use when the user builds a new CLI, adds a subcommand, asks argparse vs click vs typer, wants a CLI reviewed, or reports that a tool breaks in pipes, cron or CI.
license: MIT
compatibility: Python 3.8+ standard library only. The audit reads source with ast and never runs it.
metadata:
  author: Saizul Amin
  version: "0.1.0"
---

# CLI design

A good CLI is predictable for humans and scriptable for machines: help that shows
examples, data on stdout, errors on stderr, documented exit codes, and nothing
destructive without a dry run or confirmation.

Paths below are relative to this skill's folder (in Claude Code: `${CLAUDE_SKILL_DIR}`).

## When to use

- Building a new command-line tool or adding subcommands
- Choosing between argparse, click and typer
- Reviewing a CLI, or a tool that misbehaves in pipes, cron jobs or CI
- Adding `--json`, `--dry-run`, config files or environment variables

## When not to use

- Registering the command in packaging metadata only: `pyproject-packaging`
- Logging setup and exception design inside the tool: `logging-and-errors`
- Full-screen terminal UIs (Textual, curses): different design rules

## Workflow

1. **Clarify the interface first.** Who calls it (humans, scripts, CI)? List the
   commands as `tool VERB [OPTIONS] ARGS` lines with one example each before writing
   code. Required inputs are positional arguments; everything optional is a flag.
2. **Choose the framework** (details in [references/frameworks.md](references/frameworks.md)):
   - `argparse`: no dependencies; right for small tools, scripts shipped in a repo and
     anything that must run on a bare Python.
   - `click`: large command trees, plugins, rich parameter types, prompts, testing via `CliRunner`.
   - `typer`: type-hint-driven click; good when the team already writes typed code.
   Keep the framework the project already uses.
3. **Start from the template** for argparse tools: copy
   [assets/cli_template.py](assets/cli_template.py) to `src/<pkg>/cli.py`. It implements
   subcommands, `--version`, `--json`, `-v/-q`, stdin `-`, `--dry-run`/`--yes`, an error
   class that prints `tool: error: ...` without a traceback, and the exit codes below.
4. **Apply the conventions** in [references/conventions.md](references/conventions.md):
   - stdout = result data only; logs, progress and errors go to stderr.
   - Exit codes: `0` ok, `1` failure or "found something" (like grep), `2` usage error,
     `130` Ctrl-C. Document them in `--help`.
   - `--json` output is stable: documented keys, no log lines mixed in.
   - Destructive actions: `--dry-run` shows the plan; real runs ask unless `--yes`, and
     refuse to prompt when stdin is not a TTY.
   - Config precedence: flags > environment variables > config file > defaults.
   - Never accept secrets as flags (they land in shell history and `ps`); read them from
     an environment variable or a file.
5. **Audit (read-only).**
   ```bash
   python3 scripts/cli_audit.py src/mypkg/cli.py
   python3 scripts/cli_audit.py src/ --json --fail-on low
   ```
   Exit 1 = findings at or above `--fail-on` (default `medium`). Rules are listed in
   [references/conventions.md](references/conventions.md#audit-rules).
6. **Register and test.** Add `[project.scripts] tool = "mypkg.cli:main"`, make `main()`
   accept `argv` and return an int, and test it directly:
   ```python
   def test_count_json(capsys, tmp_path):
       f = tmp_path / "a.txt"
       f.write_text("x\nTODO\n")
       assert main(["count", "TODO", str(f), "--json"]) == 0
       assert json.loads(capsys.readouterr().out)["matches"] == [2]
   ```
   Then check `tool --help`, `tool --version`, `echo x | tool count x -`, and `tool ... | head -1`.

## Output

```
CLI review: src/acme/cli.py (argparse, 4 subcommands)

MEDIUM error-stdout (line 88): print("Error: config missing") -> stderr, exit 2
MEDIUM destructive-no-dry-run (line 140): shutil.rmtree in `prune` -> add --dry-run and --yes
LOW    no-version -> parser.add_argument("--version", action="version", ...)
INFO   no-json -> `acme status --json` for the CI job that parses this output

Proposed interface:
  acme prune [--older-than DAYS] [--dry-run] [--yes]
Patch attached; tests for exit codes 0/1/2 added.
```
