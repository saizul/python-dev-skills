#!/usr/bin/env python3
"""Find common smells in pytest test files with the ast module (code is never executed).

Checks: time.sleep in tests, print() calls, test functions without any assertion,
bare/broad except blocks, always-true asserts (assert on a tuple or non-empty string),
comparisons to True/False/None with ==, unconditional skips and xfails without a reason,
pytest.raises(Exception) without match=,
hard-coded /tmp paths, os.environ writes, unittest-style assert methods in pytest
tests and tests that return a value.
Read-only. Exit codes: 0 = no findings at or above --fail-on, 1 = findings, 2 = error.
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from pathlib import Path

SEVERITIES = ["info", "low", "medium", "high"]
ASSERTING_CALLS = {
    "raises",
    "warns",
    "deprecated_call",
    "fail",
    "approx",
}
UNITTEST_ASSERTS = {
    "assertEqual",
    "assertTrue",
    "assertFalse",
    "assertIn",
    "assertIsNone",
    "assertIsNotNone",
    "assertRaises",
    "assertNotEqual",
    "assertGreater",
    "assertLess",
}
RULES = {
    "sleep": ("medium", "time.sleep() in a test makes it slow and flaky", "wait on a condition, or patch time"),
    "print": ("low", "print() in a test; output is hidden unless the test fails", "assert on the value, or use capsys"),
    "no-assert": ("medium", "test has no assert, pytest.raises or mock assertion", "assert the expected outcome"),
    "broad-except": ("high", "broad except in a test can swallow the failure", "use pytest.raises(SpecificError)"),
    "always-true": ("high", "assert on a tuple or non-empty literal is always true", "assert cond, 'message'"),
    "eq-singleton": ("low", "comparison to True/False/None with ==", "use `assert x`, `assert not x` or `is None`"),
    "skip-no-reason": ("low", "skip without a reason", 'pytest.mark.skip(reason="...")'),
    "xfail-no-reason": ("low", "xfail without a reason", 'pytest.mark.xfail(reason="...", strict=True)'),
    "raises-broad": (
        "medium",
        "pytest.raises(Exception) passes on any error, including the bug you are testing for",
        "raise and expect a specific exception class, or add match=",
    ),
    "tmp-path": ("medium", "hard-coded /tmp path; tests collide when run in parallel", "use the tmp_path fixture"),
    "environ-write": ("medium", "os.environ is changed and leaks into other tests", "monkeypatch.setenv/delenv"),
    "unittest-assert": ("info", "unittest assert method in a pytest-style test", "plain assert gives better diffs"),
    "return-value": ("medium", "test returns a value (pytest warns; the value is ignored)", "assert instead of return"),
    "syntax": ("high", "file does not parse", "fix the syntax error"),
}


def _call_name(node: ast.AST) -> str:
    if isinstance(node, ast.Call):
        node = node.func
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


class _Visitor(ast.NodeVisitor):
    def __init__(self, path: str) -> None:
        self.path = path
        self.findings: list[dict] = []
        self.sleep_names: set[str] = set()

    def add(self, rule: str, node: ast.AST, test: str = "") -> None:
        sev, msg, fix = RULES[rule]
        self.findings.append(
            {
                "file": self.path,
                "line": getattr(node, "lineno", 0),
                "test": test,
                "rule": rule,
                "severity": sev,
                "message": msg,
                "fix": fix,
            }
        )

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.module == "time":
            for alias in node.names:
                if alias.name == "sleep":
                    self.sleep_names.add(alias.asname or alias.name)

    def check_module_level(self, tree: ast.Module) -> None:
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                self.visit_ImportFrom(node)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                for dec in node.decorator_list:
                    self._check_skip(dec)

    def _check_skip(self, dec: ast.AST) -> None:
        name = _call_name(dec)
        if name.endswith("mark.skip") and (not isinstance(dec, ast.Call) or not (dec.args or dec.keywords)):
            self.add("skip-no-reason", dec)
        elif name.endswith("mark.xfail"):
            has_reason = isinstance(dec, ast.Call) and (
                any(k.arg == "reason" for k in dec.keywords) or len(dec.args) >= 2
            )
            if not has_reason:
                self.add("xfail-no-reason", dec)

    def check_test(self, fn: ast.FunctionDef | ast.AsyncFunctionDef, in_unittest_class: bool) -> None:
        has_assert = False
        for node in ast.walk(fn):
            if isinstance(node, ast.Assert):
                has_assert = True
                tuple_assert = isinstance(node.test, ast.Tuple) and bool(node.test.elts)
                str_assert = (
                    isinstance(node.test, ast.Constant) and isinstance(node.test.value, str) and node.test.value
                )
                if tuple_assert or str_assert:
                    self.add("always-true", node, fn.name)
                elif isinstance(node.test, ast.Compare) and any(
                    isinstance(op, (ast.Eq, ast.NotEq)) for op in node.test.ops
                ):
                    if any(
                        isinstance(c, ast.Constant) and (c.value is None or isinstance(c.value, bool))
                        for c in node.test.comparators
                    ):
                        self.add("eq-singleton", node, fn.name)
            elif isinstance(node, ast.Call):
                name = _call_name(node)
                last = name.rsplit(".", 1)[-1]
                if name in ("time.sleep", "asyncio.sleep") or name in self.sleep_names:
                    self.add("sleep", node, fn.name)
                elif name == "print":
                    self.add("print", node, fn.name)
                if (name.startswith("pytest.") and last in ASSERTING_CALLS) or last in ("raises", "warns"):
                    has_assert = True
                if name in ("pytest.raises", "raises") and _is_broad_raises(node):
                    self.add("raises-broad", node, fn.name)
                if last.startswith(("assert", "check", "verify", "expect")):
                    has_assert = True  # mock.assert_called_once, self.assertEqual, helpers, snapshot libraries
                if (
                    last in UNITTEST_ASSERTS
                    and not in_unittest_class
                    and isinstance(node.func, ast.Attribute)
                    and _call_name(node.func.value) == "self"
                ):
                    self.add("unittest-assert", node, fn.name)
                if name in ("os.environ.update", "os.environ.pop", "os.environ.setdefault", "os.putenv"):
                    self.add("environ-write", node, fn.name)
                for arg in [*node.args, *(k.value for k in node.keywords)]:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value.startswith("/tmp/"):
                        self.add("tmp-path", arg, fn.name)
            elif isinstance(node, ast.ExceptHandler):
                broad = node.type is None or (
                    isinstance(node.type, ast.Name) and node.type.id in ("Exception", "BaseException")
                )
                if broad:
                    self.add("broad-except", node, fn.name)
            elif isinstance(node, (ast.Assign, ast.AugAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for t in targets:
                    if isinstance(t, ast.Subscript) and _call_name(t.value) == "os.environ":
                        self.add("environ-write", node, fn.name)
            elif isinstance(node, ast.Delete):
                for t in node.targets:
                    if isinstance(t, ast.Subscript) and _call_name(t.value) == "os.environ":
                        self.add("environ-write", node, fn.name)
            elif isinstance(node, ast.Return) and node.value is not None:
                if not (isinstance(node.value, ast.Constant) and node.value.value is None):
                    # ignore returns inside nested helper functions
                    if node in _direct_returns(fn):
                        self.add("return-value", node, fn.name)
        if not has_assert:
            self.add("no-assert", fn, fn.name)


BROAD_EXCEPTIONS = {"Exception", "BaseException"}


def _is_broad_raises(call: ast.Call) -> bool:
    """pytest.raises(Exception) or raises((ValueError, Exception)) with no match= keyword."""
    if not call.args or any(k.arg == "match" for k in call.keywords):
        return False
    first = call.args[0]
    names = first.elts if isinstance(first, ast.Tuple) else [first]
    return any(isinstance(n, ast.Name) and n.id in BROAD_EXCEPTIONS for n in names)


def _direct_returns(fn: ast.AST) -> list[ast.Return]:
    out = []
    stack = list(ast.iter_child_nodes(fn))
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        if isinstance(node, ast.Return):
            out.append(node)
        stack.extend(ast.iter_child_nodes(node))
    return out


def _is_fixture(fn: ast.AST) -> bool:
    return any(_call_name(d).endswith("fixture") for d in getattr(fn, "decorator_list", []))


def scan_source(source: str, path: str = "<string>") -> list[dict]:
    v = _Visitor(path)
    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError as exc:
        v.add("syntax", exc)  # type: ignore[arg-type]
        return v.findings
    v.check_module_level(tree)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
            if not _is_fixture(node):
                v.check_test(node, False)
        elif isinstance(node, ast.ClassDef):
            is_unittest = any(_call_name(b).endswith("TestCase") for b in node.bases)
            if not (node.name.startswith("Test") or is_unittest):
                continue
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test"):
                    v.check_test(item, is_unittest)
    return v.findings


def iter_files(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for p in paths:
        if p.is_dir():
            for f in sorted(p.rglob("*.py")):
                parts = set(f.parts)
                if parts & {".venv", "venv", ".tox", "node_modules", "site-packages", "__pycache__"}:
                    continue
                if f.name.startswith("test_") or f.name.endswith("_test.py"):
                    files.append(f)
        else:
            files.append(p)
    return files


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("paths", nargs="+", type=Path, help="test files or directories (test_*.py, *_test.py)")
    p.add_argument("--json", action="store_true", help="print JSON")
    p.add_argument("--fail-on", choices=SEVERITIES, default="medium", help="exit 1 at or above (default: medium)")
    p.add_argument("--ignore", action="append", default=[], metavar="RULE", help=f"skip a rule: {', '.join(RULES)}")
    args = p.parse_args(argv)
    findings: list[dict] = []
    files = iter_files(args.paths)
    for f in files:
        try:
            src = f.read_text(encoding="utf-8")
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        findings += [x for x in scan_source(src, str(f)) if x["rule"] not in args.ignore]
    rank = SEVERITIES.index(args.fail_on)
    failing = [f for f in findings if SEVERITIES.index(f["severity"]) >= rank]
    if args.json:
        print(json.dumps({"files": len(files), "findings": findings, "failing": len(failing)}, indent=2))
    else:
        for f in sorted(findings, key=lambda x: (x["file"], x["line"])):
            where = f" in {f['test']}" if f["test"] else ""
            print(f"{f['file']}:{f['line']}: {f['severity'].upper()} {f['rule']}{where}: {f['message']} -> {f['fix']}")
        by_rule: dict[str, int] = {}
        for f in findings:
            by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
        summary = ", ".join(f"{k} {n}" for k, n in sorted(by_rule.items(), key=lambda kv: -kv[1])) or "none"
        print(f"\n{len(files)} files, {len(findings)} findings ({summary})")
    return 1 if failing else 0


if __name__ == "__main__":
    sys.exit(main())
