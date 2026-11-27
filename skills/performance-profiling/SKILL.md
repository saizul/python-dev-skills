---
name: performance-profiling
description: Find and fix real performance bottlenecks in Python code with a measure-first workflow - reproducible benchmark, cProfile and pstats (tottime vs cumtime, callers), timeit and pytest-benchmark for micro-benchmarks, wall-clock vs CPU time, sampling profilers (py-spy, Scalene, pyinstrument) for production and async code, tracemalloc for memory, python -X importtime for slow startup, then targeted fixes (algorithms, caching, batching I/O, vectorizing). Includes a script that summarizes a pstats dump or saved cProfile text output - top functions by own and cumulative time, time split between your code, stdlib, third-party and C builtins, and flags for dominant functions, very high call counts, deep recursion, time spent waiting on I/O or locks and import-heavy startup, with a --budget exit code for CI. Use when the user says code, a test suite, a CLI or an endpoint is slow, shares profiler output, asks how to profile Python, or wants to compare before and after an optimization.
license: MIT
compatibility: Python 3.8+ standard library only (cProfile, pstats). Optional tools mentioned (py-spy, Scalene, pyinstrument) are installed by the user.
metadata:
  author: Saizul Amin
  version: "0.1.0"
---

# Performance profiling

Measure, find the one thing that dominates, fix it, measure again. No optimization
without a number before and after.

Paths below are relative to this skill's folder (in Claude Code: `${CLAUDE_SKILL_DIR}`).

## When to use

- "This function / script / endpoint / test suite is slow"
- The user shares `cProfile` / `pstats` output or a `.prof` file
- Choosing a profiler, or comparing performance before and after a change
- Slow startup (imports), memory growth

## When not to use

- Slow tests caused by sleeps and fixtures: `pytest-patterns` finds `time.sleep` in tests
- Database query tuning inside the database (EXPLAIN plans): use the database's tools
- Correctness bugs; profile only code that already works and has tests

## Workflow

1. **Define the measurement.** Which input, which command, what is "fast enough"?
   Build a repeatable run (fixed input file, warm cache or not, same machine) and record
   the baseline wall time: `python -m timeit`, `hyperfine 'python app.py data.csv'`, or
   `time python app.py`. Run it 3+ times; note the variance.
2. **Decide CPU or waiting.** Compare wall time with CPU time (`/usr/bin/time -v` or
   `time` user+sys). Wall much larger than CPU means I/O, network, locks or sleeps:
   deterministic profilers overstate Python overhead there; prefer py-spy/pyinstrument
   (see [references/tools.md](references/tools.md)).
3. **Profile.**
   ```bash
   python -m cProfile -o out.prof app.py data.csv        # whole program
   python -m cProfile -o out.prof -m mypkg.cli run        # a module / entry point
   pytest tests/test_slow.py -p no:cacheprovider --profile  # with pytest-profiling, if installed
   ```
   For a single function, wrap it with `cProfile.Profile()` as a context manager
   (Python 3.8+: `with cProfile.Profile() as pr: ...; pr.dump_stats("out.prof")`).
4. **Summarize (read-only).**
   ```bash
   python3 scripts/profile_summary.py out.prof --include src/mypkg
   python3 scripts/profile_summary.py out.prof --top 25 --json
   python3 scripts/profile_summary.py cprofile.txt         # saved text output also works
   python3 scripts/profile_summary.py out.prof --budget 2.5   # exit 1 if total > 2.5 s
   ```
   Only load `.prof` files the user created. Exit 2 = unreadable input.
5. **Interpret.**
   - High **tottime**: the work is inside that function. Look at its loop body.
   - High **cumtime**, low tottime: it calls something slow; follow it down with
     `pstats` (`p.print_callees("name")`) or a flame graph.
   - `call-heavy` flag: millions of tiny calls; hoist work out of the loop, cache,
     batch, or use a C-implemented builtin (`sum`, `str.join`, `collections.Counter`).
   - `waiting` flag: fix concurrency or I/O (connection pooling, batching requests,
     async, threads for blocking I/O), not the Python code.
   - `imports` flag: lazy-import heavy modules; check with `python -X importtime -c "import mypkg"`.
   Fix patterns by symptom are in [references/fixes.md](references/fixes.md).
6. **Fix one thing at a time**, keeping the tests green. Show the user the change and
   the expected effect before large rewrites (Cython, Rust, multiprocessing).
7. **Measure again** with the same command as step 1, and report before/after with
   variance. Add a regression guard if it matters: `pytest-benchmark` or the `--budget` flag.

## Output

```
Baseline: python app.py orders.csv  8.4 s (3 runs, +/- 0.2 s), CPU-bound

profile: 8.210 s, 41,882,113 calls
time split: project 71%, builtin 22%, stdlib 6%
[dominant] src/acme/match.py:40(find_customer): 64% own time
[call-heavy] {method 'lower' of 'str' objects}: 12,000,000 calls

Cause: linear search over 20k customers for each of 600 orders (O(n*m)).
Fix: build a dict keyed by normalized email once.
After: 0.9 s (-89%), tests pass; benchmark added in tests/test_perf.py.
```
