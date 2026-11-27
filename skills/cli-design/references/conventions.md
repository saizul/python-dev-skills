# CLI conventions

## Streams

- **stdout**: the result. Lines or JSON that another program can parse.
- **stderr**: logs, progress bars, warnings, errors, prompts.
- Detect a terminal with `sys.stdout.isatty()`: colour and progress only when true, and
  respect `NO_COLOR` (any value disables colour) and `FORCE_COLOR`.
- Handle `BrokenPipeError` (output piped into `head`) quietly.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Success (for checkers: no findings) |
| 1 | General failure, or "found something" (grep, linters) |
| 2 | Usage error: bad flags or arguments, missing input file (argparse uses 2) |
| 3-125 | Tool-specific, documented in `--help` |
| 126/127 | Reserved by shells (not executable / not found) |
| 128+N | Killed by signal N; 130 = Ctrl-C (SIGINT) |

Return the code from `main()` and call `sys.exit(main())` once, in the `__main__` guard.
Do not call `sys.exit` deep inside library code; raise an exception and map it in `main()`.

## Output formats

- `--json` (or `--format json`) prints one JSON document; for streams use JSON Lines.
- Keep keys stable and documented; add keys rather than renaming.
- Human output may change between versions; JSON output is an API.
- Never mix log lines into JSON stdout.

## Inputs

- Positional arguments for the thing being operated on; flags for modifiers.
- `-` means stdin (and stdout for `--output -`).
- Long flags with kebab-case (`--dry-run`); short flags only for frequent options.
- Repeating flags (`--exclude a --exclude b`) beat comma-separated strings.
- Secrets come from environment variables, files (`--token-file`) or a keyring, never flags.

## Configuration precedence

`flags > environment variables (ACME_*) > project config (./acme.toml or [tool.acme] in
pyproject.toml) > user config (~/.config/acme/config.toml, XDG_CONFIG_HOME) > defaults`.
Show the effective config with `acme config show`.

## Safety for destructive commands

1. `--dry-run` / `-n` prints exactly what would change.
2. Without `--yes`, ask for confirmation, and refuse (exit 2) if stdin is not a TTY.
3. Print what was done to stderr; with `--json`, list it.
4. Prefer moving to a trash/backup location over deleting.

## Help text

- One-line description, then usage, then 2-4 examples in the epilog.
- Every option has help text, a default shown where it matters, and units (`--timeout SECONDS`).
- `--help` and `--version` work without config files or network access.

## Audit rules

`scripts/cli_audit.py` rules:

| Rule | Severity | Meaning |
| --- | --- | --- |
| `os-exit` | high | `os._exit()` skips cleanup and buffered output |
| `shell-true` | medium | `subprocess` with `shell=True` |
| `exit-builtin` | medium | `exit()`/`quit()` (site builtins) instead of `sys.exit` |
| `exit-range` | medium | literal exit code outside 0-255 |
| `error-stdout` | medium | `print("Error ...")` / `click.echo("error ...")` to stdout |
| `destructive-no-dry-run` | medium | `rmtree`/`unlink`/`os.remove` with no `--dry-run`/`--check` flag in the file |
| `input-no-tty` | low | `input()` with no `isatty` check and no `--yes` flag |
| `no-version` | low | argparse/click/typer program without `--version` |
| `no-main-guard` | low | script with a shebang runs calls at import time |
| `no-description` | low | `ArgumentParser()` without `description` |
| `filetype` | info | `argparse.FileType` |
| `no-json` | info | no `--json`/`--format`/`--output` option |
| `no-framework` | info | hand-parsed `sys.argv` |

The audit is per file: a flag defined in another module (shared parent parser) is not
seen. Use `--ignore RULE` for those cases.
