#!/usr/bin/env python3
"""Audit Python source for error-handling and logging anti-patterns (static, via ast).

Checks: bare except, swallowed exceptions (except ...: pass), new exceptions raised in an
except block without "from", "raise e" instead of a bare raise, logger.error in an except
block without exc_info, logger.exception outside an except block, eager f-string/format/%
formatting in logging calls, the deprecated logger.warn, root-logger calls
(logging.info) and logging.basicConfig at import time in library modules, raising bare
Exception, unbounded "while True" retry loops and print() in library code.
Read-only, never imports the audited code. Exit codes: 0 ok, 1 findings at or above
--fail-on, 2 error.
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from pathlib import Path

SEVERITIES = ["info", "low", "medium", "high"]
LOG_METHODS = {"debug", "info", "warning", "warn", "error", "exception", "critical", "log"}
APP_FILES = {"__main__.py", "cli.py", "main.py", "manage.py", "app.py", "wsgi.py", "asgi.py", "conftest.py"}
RULES = {
    "bare-except": ("high", "bare 'except:' also catches KeyboardInterrupt and SystemExit", "except SpecificError:"),
    "swallowed": ("high", "exception caught and silently ignored", "log it, handle it, or let it propagate"),
    "raise-without-from": (
        "medium",
        "new exception raised while handling another without 'from'",
        "raise NewError(...) from exc (or 'from None' to hide the cause on purpose)",
    ),
    "error-no-traceback": (
        "medium",
        "logger.error() in an except block drops the traceback",
        "logger.exception(...) or exc_info=True",
    ),
    "unbounded-retry": (
        "medium",
        "'while True' retry loop with no attempt limit",
        "cap attempts and use exponential backoff with jitter",
    ),
    "basicconfig-in-library": (
        "medium",
        "logging.basicConfig() at import time in a library module",
        "configure logging only in the application entry point",
    ),
    "raise-e": ("low", "'raise e' re-raises with an extra traceback frame", "use a bare 'raise'"),
    "eager-format": (
        "low",
        "log message formatted eagerly (f-string, .format or %)",
        "logger.info('user %s', user_id) or pass fields via extra=",
    ),
    "root-logger": (
        "low",
        "module-level logging.info() etc. use the root logger",
        "logger = logging.getLogger(__name__)",
    ),
    "generic-raise": (
        "low",
        "raising bare Exception makes callers catch everything",
        "raise a specific exception class",
    ),
    "warn-deprecated": ("low", "logger.warn() is a deprecated alias", "logger.warning()"),
    "exception-outside-except": (
        "low",
        "logger.exception() outside an except block logs 'NoneType: None'",
        "logger.error()",
    ),
    "print-in-library": ("info", "print() in library code bypasses logging configuration", "use a logger"),
    "syntax": ("high", "file does not parse", "fix the syntax error"),
}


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


def _is_log_call(call: ast.Call) -> str | None:
    """Return the method name when this looks like a logging call."""
    if not isinstance(call.func, ast.Attribute) or call.func.attr not in LOG_METHODS:
        return None
    owner = _name(call.func.value).lower()
    if owner == "logging" or "log" in owner.rsplit(".", 1)[-1]:
        return call.func.attr
    return None


def _is_main_guard(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.If)
        and isinstance(node.test, ast.Compare)
        and _name(node.test.left) == "__name__"
        and any(isinstance(c, ast.Constant) and c.value == "__main__" for c in node.test.comparators)
    )


class Auditor(ast.NodeVisitor):
    def __init__(self, path: str, library: bool) -> None:
        self.path = path
        self.library = library
        self.findings: list[dict] = []
        self.handlers: list[ast.ExceptHandler] = []
        self.func_depth = 0
        self.func_has_try: list[bool] = []
        self.in_main = False

    def add(self, rule: str, node: ast.AST) -> None:
        sev, msg, fix = RULES[rule]
        self.findings.append(
            {
                "file": self.path,
                "line": getattr(node, "lineno", 0),
                "rule": rule,
                "severity": sev,
                "message": msg,
                "fix": fix,
            }
        )

    # scopes -----------------------------------------------------------
    def visit_FunctionDef(self, node: ast.AST) -> None:
        self.func_depth += 1
        self.func_has_try.append(any(isinstance(n, ast.Try) for n in ast.walk(node)))
        saved, self.handlers = self.handlers, []
        self.generic_visit(node)
        self.handlers = saved
        self.func_has_try.pop()
        self.func_depth -= 1

    visit_AsyncFunctionDef = visit_FunctionDef
    visit_Lambda = visit_FunctionDef

    def visit_If(self, node: ast.If) -> None:
        if _is_main_guard(node):
            saved, self.in_main = self.in_main, True
            self.generic_visit(node)
            self.in_main = saved
        else:
            self.generic_visit(node)

    # exceptions -------------------------------------------------------
    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.type is None:
            self.add("bare-except", node)
        broad = node.type is None or (
            isinstance(node.type, ast.Name) and node.type.id in ("Exception", "BaseException")
        )
        body = [s for s in node.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
        if broad and all(isinstance(s, (ast.Pass, ast.Continue)) for s in body):
            self.add("swallowed", node)
        self.handlers.append(node)
        self.generic_visit(node)
        self.handlers.pop()

    def visit_Raise(self, node: ast.Raise) -> None:
        if node.exc is not None:
            if _name(node.exc) in ("Exception", "BaseException"):
                self.add("generic-raise", node)
            if self.handlers:
                handler = self.handlers[-1]
                if isinstance(node.exc, ast.Name) and node.exc.id == handler.name:
                    self.add("raise-e", node)
                elif node.cause is None and isinstance(node.exc, ast.Call):
                    self.add("raise-without-from", node)
        self.generic_visit(node)

    def visit_While(self, node: ast.While) -> None:
        if isinstance(node.test, ast.Constant) and node.test.value is True:
            tries = [n for n in ast.walk(node) if isinstance(n, ast.Try)]
            for t in tries:
                for h in t.handlers:
                    exits = any(isinstance(n, (ast.Raise, ast.Return, ast.Break)) for n in ast.walk(h))
                    if not exits:
                        self.add("unbounded-retry", node)
                        break
                else:
                    continue
                break
        self.generic_visit(node)

    # calls ------------------------------------------------------------
    def visit_Call(self, node: ast.Call) -> None:
        name = _name(node)
        method = _is_log_call(node)
        if method:
            if method == "warn":
                self.add("warn-deprecated", node)
            if method == "error" and self.handlers and not any(k.arg == "exc_info" for k in node.keywords):
                self.add("error-no-traceback", node)
            # Only inside functions that use try: a helper called from an except block is legitimate.
            if method == "exception" and not self.handlers and self.func_has_try and self.func_has_try[-1]:
                self.add("exception-outside-except", node)
            msg_index = 1 if method == "log" else 0
            if len(node.args) > msg_index:
                msg = node.args[msg_index]
                eager = (
                    isinstance(msg, ast.JoinedStr)
                    and any(isinstance(v, ast.FormattedValue) for v in msg.values)
                    or (isinstance(msg, ast.Call) and isinstance(msg.func, ast.Attribute) and msg.func.attr == "format")
                    or (isinstance(msg, ast.BinOp) and isinstance(msg.op, ast.Mod))
                )
                if eager:
                    self.add("eager-format", node)
            if self.library and name.startswith("logging.") and name.split(".")[1] in LOG_METHODS:
                self.add("root-logger", node)
        if name == "logging.basicConfig" and self.library and not self.func_depth and not self.in_main:
            self.add("basicconfig-in-library", node)
        if name == "print" and self.library and not self.in_main:
            self.add("print-in-library", node)
        self.generic_visit(node)


def is_library_file(path: str) -> bool:
    p = Path(path)
    if p.name in APP_FILES or p.name.startswith("test_") or p.name.endswith("_test.py"):
        return False
    return not ({"scripts", "tests", "bin", "examples", "docs"} & set(p.parts))


def audit_source(source: str, path: str = "<string>", library: bool | None = None) -> list[dict]:
    lib = is_library_file(path) if library is None else library
    a = Auditor(path, lib)
    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError as exc:
        a.add("syntax", exc)  # type: ignore[arg-type]
        return a.findings
    a.visit(tree)
    return a.findings


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("paths", nargs="+", type=Path, help="Python files or directories")
    p.add_argument("--json", action="store_true", help="print JSON")
    p.add_argument("--fail-on", choices=SEVERITIES, default="medium", help="exit 1 at or above (default: medium)")
    p.add_argument("--ignore", action="append", default=[], metavar="RULE", help=f"skip a rule: {', '.join(RULES)}")
    p.add_argument(
        "--app",
        action="store_true",
        help="treat every file as application code (skip library-only rules)",
    )
    args = p.parse_args(argv)
    files: list[tuple[Path, Path]] = []  # (file, path used to decide library vs application)
    for path in args.paths:
        if path.is_dir():
            skip = {".venv", "venv", ".tox", "node_modules", "site-packages", "__pycache__", "build", "dist"}
            for f in sorted(path.rglob("*.py")):
                rel = f.relative_to(path)
                if not skip & set(rel.parts):
                    files.append((f, rel))
        else:
            try:
                rel = path.resolve().relative_to(Path.cwd())
            except ValueError:
                rel = Path(path.name)
            files.append((path, rel))
    findings: list[dict] = []
    for f, rel in files:
        try:
            src = f.read_text(encoding="utf-8")
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        lib = False if args.app else is_library_file(str(rel))
        findings += [x for x in audit_source(src, str(f), lib) if x["rule"] not in args.ignore]
    rank = SEVERITIES.index(args.fail_on)
    failing = [f for f in findings if SEVERITIES.index(f["severity"]) >= rank]
    if args.json:
        print(json.dumps({"files": len(files), "findings": findings, "failing": len(failing)}, indent=2))
    else:
        for f in sorted(findings, key=lambda x: (x["file"], x["line"])):
            print(f"{f['file']}:{f['line']}: {f['severity'].upper()} {f['rule']}: {f['message']} -> {f['fix']}")
        counts: dict[str, int] = {}
        for f in findings:
            counts[f["rule"]] = counts.get(f["rule"], 0) + 1
        summary = ", ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda kv: -kv[1])) or "none"
        print(f"\n{len(files)} files, {len(findings)} findings ({summary})")
    return 1 if failing else 0


if __name__ == "__main__":
    sys.exit(main())
