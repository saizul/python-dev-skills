# Profilers and when to use them

| Tool | Type | Use for | Command |
| --- | --- | --- | --- |
| `cProfile` + `pstats` | deterministic, stdlib | CPU-bound Python, call counts | `python -m cProfile -o out.prof app.py` |
| `timeit` | micro-benchmark, stdlib | comparing two small snippets | `python -m timeit -s "import x" "x.f()"` |
| `pyinstrument` | sampling, wall clock | readable call tree, async, web requests | `pyinstrument app.py` |
| `py-spy` | sampling, attaches to a PID | production, no code change, flame graphs | `py-spy record -o flame.svg -- python app.py`, `py-spy top --pid 1234` |
| `Scalene` | sampling, CPU + memory + GPU | line-level, Python vs native time | `scalene app.py` |
| `tracemalloc` | memory, stdlib | where allocations come from | see below |
| `memray` | memory | leaks, peak memory, native allocations | `memray run app.py && memray flamegraph out.bin` |
| `-X importtime` | startup, stdlib | slow imports | `python -X importtime -c "import mypkg" 2> imports.txt` |
| `pytest-benchmark` | regression guard | track a function over time | `def test_x(benchmark): benchmark(f, arg)` |

Notes:

- cProfile adds overhead per call; code with millions of tiny calls looks slower than it
  is. Confirm with a sampling profiler before rewriting.
- py-spy may need `sudo` (or `--nonblocking`) on macOS and Linux with ptrace restrictions;
  ask the user before running anything with elevated privileges.
- Profile with production-like data sizes; O(n^2) code is fast on 100 rows.
- Python 3.12+ supports `perf` integration (`-X perf`) for Linux perf flame graphs.

## pstats interactively

```python
import pstats

p = pstats.Stats("out.prof").strip_dirs().sort_stats("cumulative")
p.print_stats(20)  # top 20
p.print_callers("find_customer")  # who calls it
p.print_callees("process_order")  # what it calls
```

Flame graph from a pstats file: `snakeviz out.prof` (browser) or
`flameprof out.prof > flame.svg`.

## Profiling one block

```python
import cProfile, pstats

with cProfile.Profile() as pr:
    run_import(path)
pstats.Stats(pr).sort_stats("tottime").print_stats(15)
pr.dump_stats("import.prof")
```

## Memory with tracemalloc

```python
import tracemalloc

tracemalloc.start(25)
before = tracemalloc.take_snapshot()
run()
after = tracemalloc.take_snapshot()
for stat in after.compare_to(before, "lineno")[:10]:
    print(stat)
```

## Async code

cProfile attributes time to the event loop's `select`, which shows up as the `waiting`
flag. Use `pyinstrument` (async-aware) or `asyncio` debug mode
(`PYTHONASYNCIODEBUG=1`, slow callback warnings over 100 ms).
