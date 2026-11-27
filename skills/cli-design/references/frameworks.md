# argparse, click, typer

| | argparse | click | typer |
| --- | --- | --- | --- |
| Dependency | stdlib | `click` | `typer` (click + rich) |
| Style | parser objects | decorators | type hints |
| Subcommands | `add_subparsers` | `@group` / `@command` | `app.command()` |
| Testing | call `main(argv)` + `capsys` | `click.testing.CliRunner` | `typer.testing.CliRunner` |
| Shell completion | third-party (`argcomplete`) | built in | built in |
| Best for | small tools, zero-dependency scripts | large command trees, plugins | typed codebases, quick tools |

## argparse essentials

```python
parser = argparse.ArgumentParser(
    prog="acme", description="...", epilog="Examples: ...", formatter_class=argparse.RawDescriptionHelpFormatter
)
parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
sub = parser.add_subparsers(dest="command", required=True)
p = sub.add_parser("sync", help="sync orders")
p.add_argument("--since", type=date.fromisoformat, help="YYYY-MM-DD")
p.add_argument("--limit", type=int, default=100)
p.add_argument("--format", choices=["text", "json"], default="text")
p.add_argument("paths", nargs="*", type=Path)
p.set_defaults(func=cmd_sync)
```

- `parents=[common]` shares flags such as `--json` between subcommands.
- `BooleanOptionalAction` (3.9+) gives `--color/--no-color`.
- `parser.error("msg")` prints usage and exits 2.
- Python 3.14 adds colour in help and `suggest_on_error`; do not rely on them if you support older versions.

## click essentials

```python
import click


@click.group()
@click.version_option(package_name="acme")
@click.option("-v", "--verbose", count=True)
@click.pass_context
def cli(ctx, verbose):
    ctx.obj = {"verbose": verbose}


@cli.command()
@click.argument("src", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--json", "as_json", is_flag=True, help="JSON output")
@click.option("--dry-run", is_flag=True)
@click.confirmation_option(prompt="Really delete?")  # adds --yes
def prune(src, as_json, dry_run): ...
```

- Errors: `raise click.UsageError(...)` (exit 2), `raise click.ClickException(...)` (exit 1).
- `click.echo(msg, err=True)` writes to stderr.
- `auto_envvar_prefix="ACME"` maps `--token` to `ACME_TOKEN`.

## typer essentials

```python
import typer
from typing import Annotated

app = typer.Typer(no_args_is_help=True)


@app.command()
def sync(
    since: Annotated[str, typer.Option(help="YYYY-MM-DD")] = "",
    json_out: Annotated[bool, typer.Option("--json")] = False,
    dry_run: bool = False,
) -> None:
    if bad:
        typer.echo("error: ...", err=True)
        raise typer.Exit(code=1)
```

Entry point: `acme = "acme.cli:app"` (a Typer instance is callable).
