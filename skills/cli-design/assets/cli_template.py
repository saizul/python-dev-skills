#!/usr/bin/env python3
"""mytool - one-line summary of what the tool does.

Copy this file to src/<package>/cli.py, rename "mytool", and register it in pyproject.toml:

    [project.scripts]
    mytool = "<package>.cli:main"

Conventions it implements:
  * subcommands with their own --help, global --verbose/--quiet and --version
  * --json for machine-readable output on stdout; human text otherwise
  * data on stdout, diagnostics and errors on stderr
  * "-" means stdin; --dry-run before any write; --yes to skip the confirmation prompt
  * exit codes: 0 ok, 1 findings/operation failed, 2 usage error, 130 interrupted
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

__version__ = "0.1.0"

EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_USAGE = 2
EXIT_INTERRUPTED = 130

log = logging.getLogger("mytool")


class CliError(Exception):
    """An expected failure: printed as 'mytool: error: ...' without a traceback."""

    def __init__(self, message: str, code: int = EXIT_FAILURE) -> None:
        super().__init__(message)
        self.code = code


def read_text(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    try:
        return Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        raise CliError(f"no such file: {path}", EXIT_USAGE) from None
    except OSError as exc:
        raise CliError(f"cannot read {path}: {exc.strerror}") from exc


def emit(args: argparse.Namespace, data: dict, text: str) -> None:
    """Write the result: JSON when --json, otherwise the human-readable text."""
    if args.json:
        json.dump(data, sys.stdout, indent=2, sort_keys=True)
        sys.stdout.write("\n")
    else:
        print(text)


def cmd_count(args: argparse.Namespace) -> int:
    text = read_text(args.file)
    lines = text.splitlines()
    matches = [i + 1 for i, line in enumerate(lines) if args.pattern in line]
    log.debug("scanned %d lines", len(lines))
    emit(
        args,
        {"file": args.file, "lines": len(lines), "matches": matches},
        f"{len(matches)} of {len(lines)} lines contain {args.pattern!r}",
    )
    # Like grep: exit 1 when nothing matched, so scripts can branch on it.
    return EXIT_OK if matches else EXIT_FAILURE


def cmd_clean(args: argparse.Namespace) -> int:
    root = Path(args.directory)
    if not root.is_dir():
        raise CliError(f"not a directory: {root}", EXIT_USAGE)
    targets = sorted(root.rglob("*.tmp"))
    if args.dry_run or not targets:
        emit(
            args,
            {"would_delete": [str(t) for t in targets]},
            "\n".join(f"would delete {t}" for t in targets) or "nothing to do",
        )
        return EXIT_OK
    if not args.yes:
        if not sys.stdin.isatty():
            raise CliError("refusing to delete without --yes when stdin is not a terminal", EXIT_USAGE)
        answer = input(f"Delete {len(targets)} files under {root}? [y/N] ")
        if answer.strip().lower() not in ("y", "yes"):
            print("aborted", file=sys.stderr)
            return EXIT_FAILURE
    for t in targets:
        t.unlink()
        log.info("deleted %s", t)
    emit(args, {"deleted": [str(t) for t in targets]}, f"deleted {len(targets)} files")
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mytool",
        description="One-line summary of what the tool does.",
        epilog="Examples:\n  mytool count TODO src/app.py\n  mytool clean build/ --dry-run",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="machine-readable output on stdout")
    verbosity = common.add_mutually_exclusive_group()
    verbosity.add_argument("-v", "--verbose", action="count", default=0, help="more logging on stderr (-vv for debug)")
    verbosity.add_argument("-q", "--quiet", action="store_true", help="only errors on stderr")

    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    p_count = sub.add_parser("count", parents=[common], help="count lines containing a pattern")
    p_count.add_argument("pattern", help="substring to look for")
    p_count.add_argument("file", nargs="?", default="-", help="input file (default: stdin)")
    p_count.set_defaults(func=cmd_count)

    p_clean = sub.add_parser("clean", parents=[common], help="delete *.tmp files under a directory")
    p_clean.add_argument("directory", help="directory to clean")
    p_clean.add_argument("-n", "--dry-run", action="store_true", help="show what would be deleted")
    p_clean.add_argument("-y", "--yes", action="store_true", help="do not ask for confirmation")
    p_clean.set_defaults(func=cmd_clean)
    return parser


def configure_logging(verbose: int, quiet: bool) -> None:
    level = logging.ERROR if quiet else (logging.WARNING, logging.INFO, logging.DEBUG)[min(verbose, 2)]
    logging.basicConfig(level=level, format="%(name)s: %(levelname)s: %(message)s", stream=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)  # exits with code 2 on usage errors
    configure_logging(args.verbose, args.quiet)
    try:
        return args.func(args)
    except CliError as exc:
        print(f"{parser.prog}: error: {exc}", file=sys.stderr)
        return exc.code
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return EXIT_INTERRUPTED
    except BrokenPipeError:
        # Output piped into `head` and closed early: exit quietly.
        sys.stderr.close()
        return EXIT_FAILURE


if __name__ == "__main__":
    sys.exit(main())
