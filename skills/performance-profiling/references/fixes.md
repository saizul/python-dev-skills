# Fixes by symptom

## One function dominates own time

- Nested loops over two collections -> index one side in a dict/set first (O(n*m) -> O(n+m)).
- `x in list` inside a loop -> `set`.
- Repeated string concatenation in a loop -> collect parts, `"".join(parts)`.
- Regex compiled in a loop -> compile once at module level.
- Pure-Python numeric loops -> NumPy/pandas vectorization, or `math.fsum`/`statistics` builtins.
- Sorting repeatedly to get the minimum -> `heapq`, or sort once.

## Very high call counts

- Attribute lookups in hot loops -> bind to a local (`append = out.append`).
- Small helper called millions of times -> inline, or `functools.lru_cache` / `cache`
  if it is pure and arguments repeat.
- Per-item object creation (dataclass per row) -> tuples or `__slots__`, or process columns.
- Logging calls with formatting in hot loops -> `logger.debug("x=%s", x)` and
  `if logger.isEnabledFor(logging.DEBUG)` for expensive arguments.

## Deep recursion

- Memoise (`functools.cache`) for overlapping subproblems.
- Convert to an explicit stack/iteration for deep trees.

## Waiting (I/O, network, locks)

- One request per item -> batch API calls, bulk inserts (`executemany`, `COPY`).
- New connection per request -> reuse a session/pool (`httpx.Client`, `requests.Session`).
- Sequential blocking I/O -> `concurrent.futures.ThreadPoolExecutor` or asyncio with a
  concurrency limit (semaphore).
- N+1 database queries -> join or prefetch (`select_related`/`prefetch_related` in Django,
  `selectinload` in SQLAlchemy).
- Lock contention -> shorter critical sections, per-key locks, or queues.

## CPU-bound and parallel

- Threads do not speed up pure-Python CPU work on the default (GIL) build -> use
  `ProcessPoolExecutor`, or a free-threaded 3.13t/3.14t build after checking dependencies.
- Hot kernels -> NumPy, Numba, Cython, mypyc, or a Rust extension (PyO3 + maturin), as a
  last step after algorithmic fixes.

## Slow startup

- `python -X importtime -c "import mypkg" 2>&1 | sort -t'|' -k2 -n | tail` shows the
  slowest imports.
- Move heavy imports (pandas, boto3, torch) into the functions that need them, especially in CLIs.
- Avoid work at import time (reading files, network calls, building big tables).

## Memory

- Read files lazily (iterate lines, `csv` reader) instead of `.read()`.
- Generators instead of building lists that are iterated once.
- `__slots__` on classes with millions of instances.
- Watch caches without bounds (`lru_cache(maxsize=None)`) in long-running processes.
