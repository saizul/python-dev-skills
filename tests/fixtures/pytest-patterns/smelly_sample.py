# Deliberately bad pytest file used by tests/test_pytest_patterns.py. Do not "fix" it.
import os
import time
import unittest
from time import sleep

import pytest


def test_waits_for_worker():
    start_worker()
    time.sleep(2)
    assert worker_done()


def test_waits_again():
    sleep(0.5)
    assert True


def test_prints_and_never_asserts():
    result = compute(3)
    print(result)


def test_swallows_failure():
    try:
        assert compute(1) == 2
    except Exception:
        pass


def test_bare_except():
    try:
        compute(None)
    except:
        assert False


def test_always_true():
    assert (compute(2) == 4, "compute is broken")


def test_string_assert():
    assert "this is always true"


def test_compare_to_none_and_true():
    assert compute(0) == None
    assert is_ready() == True


@pytest.mark.skip
def test_skipped_without_reason():
    assert compute(5) == 10


def test_tmp_and_env():
    with open("/tmp/report.txt", "w") as fh:
        fh.write("x")
    os.environ["APP_ENV"] = "test"
    os.environ.update({"DEBUG": "1"})
    del os.environ["HOME"]
    assert load_settings()


def test_returns_value():
    value = compute(2)
    return value == 4


class TestStyle:
    def test_unittest_assert_in_pytest_class(self):
        self.assertEqual(compute(1), 2)


class TestLegacy(unittest.TestCase):
    def test_unittest_style_is_fine_here(self):
        self.assertEqual(compute(1), 2)
