#!/usr/bin/env python3
"""Summarize a cProfile result: hot functions, where time goes and what to try next.

Input, auto-detected:
  * a binary pstats dump:   python -m cProfile -o out.prof app.py
  * cProfile text output:   python -m cProfile -s tottime app.py > out.txt

Prints total time and calls, the top functions by own time (tottime) and by cumulative
time, time split between your code (--include), the standard library, third-party
packages and C builtins, and flags patterns: a single dominant function, very high call
counts, deep recursion, time spent waiting (sleep, locks, sockets, select) and import-heavy
startup. Only load pstats dumps you created yourself (they are marshal data).
Exit codes: 0 = ok, 1 = total time over --budget, 2 = unreadable input.
"""

from __future__ import annotations

import argparse
import json
import pstats
import re
import sys
from pathlib import Path

ROW_RE = re.compile(
    r"^\s*(?P<ncalls>\d+(?:/\d+)?)\s+(?P<tottime>[\d.]+)\s+(?P<pt>[\d.]+)\s+(?P<cumtime>[\d.]+)\s+(?P<pc>[\d.]+)\s+(?P<loc>.+)$"
)
TOTAL_RE = re.compile(r"(\d+) function calls(?: \((\d+) primitive calls\))? in ([\d.]+) seconds")
WAIT_PATTERNS = (
    "time.sleep",
    "sleep}",
    "'acquire' of '_thread",
    "select.select",
    "'poll' of 'select",
    "'control' of 'select.kqueue",
    "'recv' of '_socket",
    "'recv_into' of '_socket",
    "'connect' of '_socket",
    "'read' of '_ssl",
    "'do_handshake' of '_ssl",
    "getaddrinfo",
    "'wait' of",
    "'join' of",
)


def _category(loc: str, include: list[str]) -> str:
    if include and any(s in loc for s in include):
        return "project"
    if loc.startswith("{") or loc.startswith("~"):
        return "builtin"
    if "site-packages" in loc or "dist-packages" in loc:
        return "third-party"
    if "<frozen" in loc or re.search(r"[/\\]lib[/\\]python3\.\d+[/\\]", loc) or "importlib" in loc:
        return "stdlib"
    return "project" if not include else "other"


def from_pstats(path: str) -> dict:
    st = pstats.Stats(path)
    rows = []
    for (file, line, func), (cc, nc, tt, ct, _callers) in st.stats.items():  # type: ignore[attr-defined]
        loc = func if file == "~" else f"{file}:{line}({func})"
        if file == "~" and not func.startswith("{"):
            loc = "{" + func.strip("<>") + "}"
        rows.append({"location": loc, "ncalls": nc, "primitive": cc, "tottime": tt, "cumtime": ct})
    return {
        "total_time": st.total_tt,  # type: ignore[attr-defined]
        "calls": st.total_calls,  # type: ignore[attr-defined]
        "primitive_calls": st.prim_calls,  # type: ignore[attr-defined]
        "rows": rows,
    }


def from_text(text: str) -> dict:
    m = TOTAL_RE.search(text)
    if not m:
        raise ValueError("no 'N function calls in X seconds' header: not cProfile output")
    rows = []
    for line in text.splitlines():
        r = ROW_RE.match(line)
        if not r:
            continue
        nc_raw = r["ncalls"]
        nc, _, prim = nc_raw.partition("/")
        rows.append(
            {
                "location": r["loc"].strip(),
                "ncalls": int(nc),
                "primitive": int(prim or nc),
                "tottime": float(r["tottime"]),
                "cumtime": float(r["cumtime"]),
            }
        )
    if not rows:
        raise ValueError("cProfile header found but no table rows")
    return {
        "total_time": float(m.group(3)),
        "calls": int(m.group(1)),
        "primitive_calls": int(m.group(2) or m.group(1)),
        "rows": rows,
    }


def load(path: str) -> dict:
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = None
    if text is not None and b"function calls" in raw[:65536]:
        return from_text(text)
    try:
        return from_pstats(path)
    except Exception as exc:  # marshal/EOF/TypeError for non-pstats data
        raise ValueError(f"not a pstats dump or cProfile text output ({type(exc).__name__})") from None


def analyse(prof: dict, top: int = 15, include: list[str] | None = None) -> dict:
    include = include or []
    total = prof["total_time"] or sum(r["tottime"] for r in prof["rows"]) or 1e-9
    rows = prof["rows"]
    for r in rows:
        r["category"] = _category(r["location"], include)
        r["own_pct"] = round(100 * r["tottime"] / total, 1)
        r["cum_pct"] = round(100 * r["cumtime"] / total, 1)
        r["percall_us"] = round(1e6 * r["tottime"] / r["ncalls"], 3) if r["ncalls"] else 0.0
    by_tottime = sorted(rows, key=lambda r: -r["tottime"])[:top]
    cum_rows = [
        r
        for r in rows
        if not re.search(r"\{built-in method builtins\.exec\}|<module>|\{method 'run' of", r["location"])
    ]
    by_cumtime = sorted(cum_rows, key=lambda r: -r["cumtime"])[:top]
    split: dict[str, float] = {}
    for r in rows:
        split[r["category"]] = split.get(r["category"], 0.0) + r["tottime"]
    flags = []
    for r in by_tottime[:5]:
        if r["own_pct"] >= 20:
            flags.append(
                {
                    "kind": "dominant",
                    "location": r["location"],
                    "detail": f"{r['own_pct']}% of all time is spent inside this function itself",
                }
            )
    for r in rows:
        if r["ncalls"] >= 100_000 and r["own_pct"] >= 5:
            flags.append(
                {
                    "kind": "call-heavy",
                    "location": r["location"],
                    "detail": f"{r['ncalls']:,} calls at {r['percall_us']} us each: batch, cache or hoist",
                }
            )
        if r["primitive"] and r["ncalls"] / r["primitive"] >= 50 and r["cum_pct"] >= 5:
            flags.append(
                {
                    "kind": "recursion",
                    "location": r["location"],
                    "detail": f"{r['ncalls']:,} calls, {r['primitive']:,} primitive: deep recursion, memoise",
                }
            )
    wait = sum(r["tottime"] for r in rows if any(p in r["location"] for p in WAIT_PATTERNS))
    if wait / total >= 0.2:
        flags.append(
            {
                "kind": "waiting",
                "location": "-",
                "detail": f"{round(100 * wait / total)}% of time is waiting (sleep, locks, sockets, select): "
                "the bottleneck is I/O or concurrency, not CPU",
            }
        )
    imports = max(
        (r["cumtime"] for r in rows if "_find_and_load" in r["location"] or "importlib._bootstrap" in r["location"]),
        default=0.0,
    )
    if imports / total >= 0.3:
        flags.append(
            {
                "kind": "imports",
                "location": "-",
                "detail": f"{round(100 * imports / total)}% of time is importing modules: check python -X importtime",
            }
        )
    return {
        "total_time": round(total, 6),
        "calls": prof["calls"],
        "primitive_calls": prof["primitive_calls"],
        "functions": len(rows),
        "by_tottime": by_tottime,
        "by_cumtime": by_cumtime,
        "time_split": {k: round(100 * v / total, 1) for k, v in sorted(split.items(), key=lambda kv: -kv[1])},
        "flags": flags,
    }


def _short(loc: str, width: int = 80) -> str:
    return loc if len(loc) <= width else "..." + loc[-(width - 3) :]


def render(a: dict) -> str:
    calls = f"{a['calls']:,} calls ({a['primitive_calls']:,} primitive)"
    out = [f"profile: {a['total_time']:.3f} s, {calls}, {a['functions']} functions"]
    out.append("time split (own time): " + ", ".join(f"{k} {v}%" for k, v in a["time_split"].items()))
    out.append("\nTop by own time (tottime):")
    out.append(f"  {'own%':>6} {'tottime':>9} {'ncalls':>10} {'us/call':>9}  function")
    for r in a["by_tottime"]:
        out.append(
            f"  {r['own_pct']:>6} {r['tottime']:>9.4f} {r['ncalls']:>10,} {r['percall_us']:>9}  {_short(r['location'])}"
        )
    out.append("\nTop by cumulative time (cumtime):")
    out.append(f"  {'cum%':>6} {'cumtime':>9} {'ncalls':>10}  function")
    for r in a["by_cumtime"]:
        out.append(f"  {r['cum_pct']:>6} {r['cumtime']:>9.4f} {r['ncalls']:>10,}  {_short(r['location'])}")
    if a["flags"]:
        out.append("\nFindings:")
        for f in a["flags"]:
            where = f" {_short(f['location'], 70)}" if f["location"] != "-" else ""
            out.append(f"  [{f['kind']}]{where}: {f['detail']}")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("profile", help="pstats dump (cProfile -o) or saved cProfile text output")
    p.add_argument("--top", type=int, default=15, help="rows per table (default: 15)")
    p.add_argument("--include", action="append", default=[], metavar="SUBSTR", help="path part that marks your code")
    p.add_argument("--budget", type=float, metavar="SECONDS", help="exit 1 if total time exceeds this")
    p.add_argument("--json", action="store_true", help="print JSON")
    args = p.parse_args(argv)
    try:
        a = analyse(load(args.profile), args.top, args.include)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    over = args.budget is not None and a["total_time"] > args.budget
    a["over_budget"] = over
    if args.json:
        print(json.dumps(a, indent=2))
    else:
        print(render(a))
        if args.budget is not None:
            print(f"\nbudget {args.budget}s: {'OVER' if over else 'ok'}")
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main())
