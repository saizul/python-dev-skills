#!/usr/bin/env python3
# A well-behaved click CLI: the audit must report nothing at medium or above.
import json
import shutil
import sys

import click


@click.group()
@click.version_option("1.0.0")
def cli():
    """Manage build caches."""


@cli.command()
@click.argument("path")
@click.option("--dry-run", is_flag=True)
@click.option("--yes", is_flag=True)
@click.option("--json", "as_json", is_flag=True)
def prune(path, dry_run, yes, as_json):
    if not path:
        click.echo("error: empty path", err=True)
        sys.exit(2)
    if dry_run:
        click.echo(json.dumps({"would_delete": path}) if as_json else f"would delete {path}")
        return
    if not yes and not sys.stdin.isatty():
        click.echo("error: pass --yes", err=True)
        sys.exit(2)
    shutil.rmtree(path)


if __name__ == "__main__":
    cli()
