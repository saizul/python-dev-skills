#!/usr/bin/env python3
"""Audit a Python command-line program for common CLI design problems (static, via ast).

Detects argparse, click and typer. Checks: exit()/quit() builtins, os._exit, exit codes
outside 0-255, error messages printed to stdout, missing --version, no --json/--format
option, input() without a TTY check or --yes flag, destructive file operations without
--dry-run, subprocess with shell=True, argparse.FileType, missing __main__ guard in
scripts and argparse parsers without a description.
Read-only, never imports the audited code. Exit codes: 0 ok, 1 findings at or above
--fail-on, 2 error.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

SEVERITIES = ["info", "low", "medium", "high"]
RULES = {
    "os-exit": (
        "high",
        "os._exit() skips cleanup, atexit handlers and buffered output",
        "return an exit code from main()",
    ),
    "shell-true": ("medium", "subprocess with shell=True: arguments can inject commands", "pass a list of arguments"),
    "exit-builtin": ("medium", "exit()/quit() come from the site module and are missing under python -S", "sys.exit()"),
    "exit-range": ("medium", "exit code outside 0-255 is truncated by the OS", "use 0-125; 1 failure, 2 usage"),
    "error-stdout": ("medium", "error message printed to stdout corrupts piped output", "print(..., file=sys.stderr)"),
    "destructive-no-dry-run": ("medium", "deletes or overwrites files but has no --dry-run", "add --dry-run and --yes"),
    "input-no-tty": ("low", "input() prompt hangs in CI and pipes", "add --yes and check sys.stdin.isatty()"),
    "no-version": ("low", "no --version option", "argparse action='version' / click.version_option()"),
    "no-main-guard": ("low", "script runs code at import time (no __main__ guard)", "if __name__ == '__main__': ..."),
    "no-description": ("low", "ArgumentParser() without description; --help says nothing", "description=..."),
    "filetype": ("info", "argparse.FileType opens files at parse time and never closes them", "type=Path, open later"),
    "no-json": ("info", "no machine-readable output option", "add --json (stdout) for scripting"),
    "no-framework": ("info", "parses sys.argv by hand", "argparse (stdlib), click or typer"),
    "syntax": ("high", "file does not parse", "fix the syntax error"),
}
ERROR_PREFIX = re.compile(r"^\s*(error|fatal|warning|failed|cannot|could not)\b", re.I)
DESTRUCTIVE = {"shutil.rmtree", "os.remove", "os.unlink", "os.rmdir", "unlink", "rmtree", "rmdir"}


def _name(node: ast.AST) -> str:
    if isinstance(node, ast.Call):
        node = node.func
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


def _first_str(call: ast.Call) -> str | None:
    if not call.args:
        return None
    a = call.args[0]
    if isinstance(a, ast.Constant) and isinstance(a.value, str):
        return a.value
    if isinstance(a, ast.JoinedStr):
        return "".join(v.value for v in a.values if isinstance(v, ast.Constant) and isinstance(v.value, str))
    return None


def audit_source(source: str, path: str = "<string>") -> list[dict]:
    findings: list[dict] = []

    def add(rule: str, line: int = 0) -> None:
        sev, msg, fix = RULES[rule]
        findings.append({"file": path, "line": line, "rule": rule, "severity": sev, "message": msg, "fix": fix})

    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError as exc:
        add("syntax", exc.lineno or 0)
        return findings

    strings = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    imports: set[str] = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            imports.update(a.name.split(".")[0] for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.module:
            imports.add(n.module.split(".")[0])
    framework = next((f for f in ("typer", "click", "argparse") if f in imports), None)
    uses_argv = any(isinstance(n, ast.Attribute) and _name(n) == "sys.argv" for n in ast.walk(tree))
    has_isatty = "isatty" in source
    has_yes = any(s in strings for s in ("--yes", "-y", "--force", "--assume-yes"))
    has_dry_run = any(s in strings for s in ("--dry-run", "-n", "--check", "--diff"))
    destructive_line = 0

    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        name = _name(n)
        last = name.rsplit(".", 1)[-1]
        if name in ("exit", "quit"):
            add("exit-builtin", n.lineno)
        elif name == "os._exit":
            add("os-exit", n.lineno)
        if name in ("sys.exit", "exit", "quit", "os._exit") and n.args:
            a = n.args[0]
            val = None
            if isinstance(a, ast.Constant) and isinstance(a.value, int) and not isinstance(a.value, bool):
                val = a.value
            elif isinstance(a, ast.UnaryOp) and isinstance(a.op, ast.USub) and isinstance(a.operand, ast.Constant):
                val = -a.operand.value if isinstance(a.operand.value, int) else None
            if val is not None and not 0 <= val <= 255:
                add("exit-range", n.lineno)
        if name in ("print", "click.echo", "typer.echo"):
            text = _first_str(n)
            to_stderr = any(
                (k.arg == "file" and "stderr" in _name(k.value)) or (k.arg == "err" and _is_true(k.value))
                for k in n.keywords
            )
            if text is not None and ERROR_PREFIX.match(text) and not to_stderr:
                add("error-stdout", n.lineno)
        if name == "input" and not (has_isatty or has_yes):
            add("input-no-tty", n.lineno)
        if name in DESTRUCTIVE or last in ("rmtree", "unlink") or name.endswith(".unlink"):
            destructive_line = destructive_line or n.lineno
        if last in ("run", "call", "check_call", "check_output", "Popen") and name.startswith(("subprocess", last)):
            if any(k.arg == "shell" and _is_true(k.value) for k in n.keywords):
                add("shell-true", n.lineno)
        if name.endswith("FileType") and framework == "argparse":
            add("filetype", n.lineno)
        if (
            name.endswith("ArgumentParser")
            and not n.args
            and not any(k.arg in ("description", "add_help") for k in n.keywords)
        ):
            add("no-description", n.lineno)

    if destructive_line and not has_dry_run:
        add("destructive-no-dry-run", destructive_line)

    if framework is None and uses_argv:
        add("no-framework")
    if framework is not None:
        has_version = "--version" in strings or "version_option" in source or "action='version'" in source
        if not has_version:
            add("no-version")
        if not any(s in strings for s in ("--json", "--format", "--output-format", "-o", "--output")):
            add("no-json")

    is_script = source.startswith("#!") or Path(path).name == "__main__.py"
    has_guard = any(
        isinstance(n, ast.If)
        and isinstance(n.test, ast.Compare)
        and _name(n.test.left) == "__name__"
        and any(isinstance(c, ast.Constant) and c.value == "__main__" for c in n.test.comparators)
        for n in tree.body
    )
    top_level_calls = [
        n for n in tree.body if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and _name(n.value) != "print"
    ]
    if is_script and Path(path).name != "__main__.py" and not has_guard and top_level_calls:
        add("no-main-guard", top_level_calls[0].lineno)
    return findings


def _is_true(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and node.value is True


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("paths", nargs="+", type=Path, help="Python files or directories")
    p.add_argument("--json", action="store_true", help="print JSON")
    p.add_argument("--fail-on", choices=SEVERITIES, default="medium", help="exit 1 at or above (default: medium)")
    p.add_argument("--ignore", action="append", default=[], metavar="RULE", help=f"skip a rule: {', '.join(RULES)}")
    args = p.parse_args(argv)
    files: list[Path] = []
    for path in args.paths:
        if path.is_dir():
            skip = {".venv", "venv", ".tox", "tests", "site-packages", "__pycache__"}
            files += [f for f in sorted(path.rglob("*.py")) if not skip & set(f.relative_to(path).parts)]
        else:
            files.append(path)
    findings: list[dict] = []
    for f in files:
        try:
            findings += [x for x in audit_source(f.read_text(encoding="utf-8"), str(f)) if x["rule"] not in args.ignore]
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    rank = SEVERITIES.index(args.fail_on)
    failing = [f for f in findings if SEVERITIES.index(f["severity"]) >= rank]
    if args.json:
        print(json.dumps({"files": len(files), "findings": findings, "failing": len(failing)}, indent=2))
    else:
        for f in findings:
            print(f"{f['file']}:{f['line']}: {f['severity'].upper()} {f['rule']}: {f['message']} -> {f['fix']}")
        print(f"{len(files)} files, {len(findings)} findings, {len(failing)} at or above {args.fail_on}")
    return 1 if failing else 0


if __name__ == "__main__":
    sys.exit(main())
