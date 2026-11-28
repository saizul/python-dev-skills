# find_test_smells.py rules

| Rule | Severity | Why it matters | Fix |
| --- | --- | --- | --- |
| `always-true` | high | `assert (x, "msg")` asserts a non-empty tuple; `assert "text"` is always true | `assert x, "msg"` |
| `broad-except` | high | `except:` / `except Exception:` inside a test also catches `AssertionError` | `pytest.raises(SpecificError, match=...)` |
| `no-assert` | medium | The test passes as long as nothing raises | Assert the result; for "does not raise" tests say so in the name and a comment |
| `sleep` | medium | Slow, and still races on a busy CI runner | Poll a condition with a deadline, inject a clock, `freezegun`/`time-machine` |
| `tmp-path` | medium | Fixed `/tmp/...` paths collide under `pytest -n` and leave files behind | `tmp_path` / `tmp_path_factory` |
| `environ-write` | medium | `os.environ[...] = ...` leaks into every later test | `monkeypatch.setenv` / `monkeypatch.delenv` |
| `return-value` | medium | pytest 7.2+ warns, the value is ignored, and the author probably meant `assert` | `assert` |
| `raises-broad` | medium | `pytest.raises(Exception)` also passes on a `TypeError` or `AttributeError` from the bug you are chasing | Expect the specific class, or add `match=` to pin the message |
| `skip-no-reason` | low | Nobody knows when the skip can be removed | `@pytest.mark.skip(reason="...")`, or `skipif` with a condition |
| `xfail-no-reason` | low | An unexplained xfail outlives the bug it covered; without `strict=True` it also hides the fix | `@pytest.mark.xfail(reason="issue 123", strict=True)` |
| `eq-singleton` | low | `== None` can be overridden; `== True` hides truthiness bugs | `is None`, `assert x`, `assert not x` |
| `print` | low | Output is captured and hidden; it is not a check | Assert, or use `capsys` to assert on output |
| `unittest-assert` | info | `self.assertEqual` in a pytest class loses assertion rewriting | `assert a == b` |
| `syntax` | high | The file cannot be parsed | Fix the syntax |

What counts as an assertion: `assert`, `pytest.raises`/`warns`/`fail`/`deprecated_call`,
any call whose name starts with `assert`, `check`, `verify` or `expect` (mock
assertions, `assert_frame_equal`, snapshot helpers, your own `assert_valid(x)`).

Known false positives: smoke tests that only check "does not crash" (rename them
`test_..._does_not_raise` and add `--ignore no-assert` for that file, or add a minimal
assert), deliberate sleeps in integration tests for external systems, and `/tmp` paths
used as plain string data. The scanner looks at module-level `test*` functions and
methods of `Test*` / `TestCase` classes; it does not follow helpers into other modules.
