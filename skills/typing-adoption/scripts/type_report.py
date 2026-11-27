#!/usr/bin/env python3
"""Summarize mypy or pyright output by error code and by file.

Accepts, auto-detected:
  * mypy text output        (mypy src/ > mypy.txt)
  * mypy JSON lines         (mypy -O json src/ > mypy.jsonl, mypy 1.11+)
  * pyright JSON            (pyright --outputjson > pyright.json)
  * pyright text output     (pyright > pyright.txt)

Prints totals, the most common codes with a fix hint, the files with the most errors and
modules that are already clean candidates for strict mode. Use --max-errors as a ratchet
in CI: exit 1 when the error count grows past the budget.
Exit codes: 0 = ok / under budget, 1 = over budget, 2 = unreadable input.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

MYPY_RE = re.compile(
    r"^(?P<file>[^:\n]+?):(?P<line>\d+)(?::(?P<col>\d+))?(?::\d+:\d+)?: "
    r"(?P<sev>error|warning|note): (?P<msg>.*?)(?:\s+\[(?P<code>[a-z0-9-]+)\])?$"
)
PYRIGHT_RE = re.compile(
    r"^\s*(?P<file>.+?):(?P<line>\d+):(?P<col>\d+) - (?P<sev>error|warning|information): "
    r"(?P<msg>.*?)(?:\s+\((?P<code>report\w+)\))?$"
)
PYRIGHT_FILE_RE = re.compile(r"^(/|[A-Za-z]:\\).+\.pyi?$")

HINTS = {
    "import-untyped": "install the stubs (types-*) or add the module to ignore_missing_imports per module",
    "import-not-found": "missing dependency in the type-check environment, or wrong mypy_path",
    "no-untyped-def": "annotate the function's parameters and return type",
    "no-untyped-call": "annotate the called function, or type its module first",
    "var-annotated": "annotate the empty container: items: list[str] = []",
    "arg-type": "real bug or a too-narrow annotation; check the caller",
    "assignment": "variable reused with another type; rename or widen the annotation",
    "return-value": "return type annotation does not match what is returned",
    "union-attr": "narrow Optional first: if x is None: return / assert x is not None",
    "attr-defined": "typo, missing attribute, or a dynamic attribute that needs a Protocol",
    "override": "subclass method signature is incompatible with the base class",
    "index": "indexing a type that does not support it (often Optional or object)",
    "call-arg": "wrong number or names of arguments",
    "misc": "read the message; often a decorator or metaclass the checker cannot follow",
    "no-any-return": "function annotated with a concrete type returns Any; cast or annotate the source",
    "type-arg": "add type parameters: dict[str, int] instead of dict",
    "unused-ignore": "remove the stale '# type: ignore'",
    "redundant-cast": "remove the cast",
    "reportMissingImports": "missing dependency in the analysis environment",
    "reportMissingTypeStubs": "install stubs or set reportMissingTypeStubs = false",
    "reportAttributeAccessIssue": "typo, missing attribute, or a dynamic attribute",
    "reportOptionalMemberAccess": "narrow Optional before using it",
    "reportArgumentType": "real bug or a too-narrow annotation",
    "reportReturnType": "return annotation does not match",
    "reportUnknownMemberType": "strict-mode noise from untyped libraries; type the boundary",
    "reportPossiblyUnbound": "variable assigned only in some branches",
}


def _diag(file: str, line: int, severity: str, code: str, message: str, tool: str) -> dict:
    sev = {"information": "note", "info": "note"}.get(severity, severity)
    return {"file": file, "line": line, "severity": sev, "code": code or "(none)", "message": message, "tool": tool}


def parse(text: str) -> tuple[str, list[dict]]:
    """Return (format, diagnostics). Raises ValueError for unrecognised input."""
    stripped = text.lstrip()
    if '"generalDiagnostics"' in text:
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            data = None
        if isinstance(data, dict) and "generalDiagnostics" in data:
            out = []
            for d in data["generalDiagnostics"]:
                line = d.get("range", {}).get("start", {}).get("line", -1) + 1
                out.append(
                    _diag(
                        d.get("file", "?"),
                        line,
                        d.get("severity", "error"),
                        d.get("rule", ""),
                        d.get("message", ""),
                        "pyright",
                    )
                )
            return "pyright-json", out
    if stripped.startswith("{"):
        out = []
        ok = True
        for raw in text.splitlines():
            if not raw.strip():
                continue
            try:
                d = json.loads(raw)
            except json.JSONDecodeError:
                ok = False
                break
            if not isinstance(d, dict) or "file" not in d:
                ok = False
                break
            out.append(
                _diag(
                    d["file"],
                    int(d.get("line", 0)),
                    d.get("severity", "error"),
                    d.get("code") or "",
                    d.get("message", ""),
                    "mypy",
                )
            )
        if ok and out:
            return "mypy-json", out
    mypy_out, pyright_out = [], []
    current_file = None
    for raw in text.splitlines():
        m = MYPY_RE.match(raw)
        if m and not raw.startswith(" "):
            mypy_out.append(_diag(m["file"], int(m["line"]), m["sev"], m["code"] or "", m["msg"], "mypy"))
            continue
        cont = re.search(r"\((report\w+)\)$", raw)
        if raw.startswith("    ") and cont and pyright_out and pyright_out[-1]["code"] == "(none)":
            pyright_out[-1]["code"] = cont.group(1)  # rule printed after a multi-line message
            continue
        m = PYRIGHT_RE.match(raw)
        if m:
            pyright_out.append(_diag(m["file"], int(m["line"]), m["sev"], m["code"] or "", m["msg"], "pyright"))
            continue
        if PYRIGHT_FILE_RE.match(raw.strip()) and not raw.startswith(" "):
            current_file = raw.strip()
        elif current_file and raw.startswith("  ") and " - " in raw:
            m2 = re.match(r"^\s+(\d+):(\d+) - (error|warning|information): (.*?)(?:\s+\((report\w+)\))?$", raw)
            if m2:
                pyright_out.append(_diag(current_file, int(m2[1]), m2[3], m2[5] or "", m2[4], "pyright"))
    if pyright_out and len(pyright_out) >= len(mypy_out):
        return "pyright-text", pyright_out
    if mypy_out:
        return "mypy-text", mypy_out
    if re.search(r"^Success: no issues found|0 errors, 0 warnings", text, re.M):
        return "empty", []
    if not text.strip():
        return "empty", []
    raise ValueError("no mypy or pyright diagnostics recognised")


def summarize(diags: list[dict], top: int = 10, files_checked: list[str] | None = None) -> dict:
    errors = [d for d in diags if d["severity"] == "error"]
    by_code = Counter(d["code"] for d in errors)
    by_file = Counter(d["file"] for d in errors)
    by_dir = Counter(str(Path(d["file"]).parent) for d in errors)
    ignores = sum(1 for d in diags if d["code"] in ("unused-ignore", "reportUnnecessaryTypeIgnoreComment"))
    summary = {
        "errors": len(errors),
        "warnings": sum(d["severity"] == "warning" for d in diags),
        "notes": sum(d["severity"] == "note" for d in diags),
        "files_with_errors": len(by_file),
        "by_code": [{"code": c, "count": n, "hint": HINTS.get(c, "")} for c, n in by_code.most_common(top)],
        "by_file": [{"file": f, "count": n} for f, n in by_file.most_common(top)],
        "by_directory": [{"directory": f, "count": n} for f, n in by_dir.most_common(top)],
        "stale_ignores": ignores,
    }
    if files_checked is not None:
        summary["clean_files"] = sorted(set(files_checked) - set(by_file))
    return summary


def render(fmt: str, s: dict, budget: int | None) -> str:
    lines = [f"type report ({fmt}): {s['errors']} errors, {s['warnings']} warnings in {s['files_with_errors']} files"]
    if budget is not None:
        state = "OVER" if s["errors"] > budget else "within"
        lines.append(f"budget: {s['errors']}/{budget} ({state} budget)")
    if s["by_code"]:
        lines.append("\nTop error codes:")
        for row in s["by_code"]:
            hint = f"  -> {row['hint']}" if row["hint"] else ""
            lines.append(f"  {row['count']:5}  {row['code']}{hint}")
    if s["by_file"]:
        lines.append("\nFiles with the most errors:")
        lines += [f"  {row['count']:5}  {row['file']}" for row in s["by_file"]]
    if s["by_directory"]:
        lines.append("\nBy directory:")
        lines += [f"  {row['count']:5}  {row['directory']}" for row in s["by_directory"]]
    if s.get("clean_files"):
        lines.append(f"\nAlready clean ({len(s['clean_files'])} files) - candidates for strict overrides:")
        lines += [f"  {f}" for f in s["clean_files"][:20]]
    if s["stale_ignores"]:
        lines.append(f"\n{s['stale_ignores']} unused '# type: ignore' comments can be deleted")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("report", help="file with mypy/pyright output, or - for stdin")
    p.add_argument("--json", action="store_true", help="print JSON")
    p.add_argument("--top", type=int, default=10, help="rows per table (default: 10)")
    p.add_argument("--max-errors", type=int, metavar="N", help="exit 1 if there are more than N errors")
    p.add_argument("--source", type=Path, metavar="DIR", help="source directory; lists .py files with no errors")
    args = p.parse_args(argv)
    try:
        text = sys.stdin.read() if args.report == "-" else Path(args.report).read_text(encoding="utf-8")
        fmt, diags = parse(text)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    files = None
    if args.source:
        files = sorted(str(p) for p in args.source.rglob("*.py"))
        # Normalise reported paths to the same form when they are relative.
        for d in diags:
            if not Path(d["file"]).is_absolute() and not d["file"].startswith(str(args.source)):
                d["file"] = str(args.source / d["file"]) if (args.source / d["file"]).exists() else d["file"]
    s = summarize(diags, args.top, files)
    if args.json:
        print(json.dumps({"format": fmt, **s}, indent=2))
    else:
        print(render(fmt, s, args.max_errors))
    return 1 if args.max_errors is not None and s["errors"] > args.max_errors else 0


if __name__ == "__main__":
    sys.exit(main())
