# A clean pytest file: the scanner must report nothing here.
import json
from unittest import mock

import pytest


@pytest.fixture
def payload():
    return {"id": 1}


@pytest.mark.parametrize(("raw", "expected"), [("1", 1), ("2", 2)])
def test_parse(raw, expected):
    assert int(raw) == expected


def test_raises():
    with pytest.raises(ValueError, match="invalid literal"):
        int("x")


def test_mock_assertion():
    sender = mock.Mock()
    sender.send("hello")
    sender.send.assert_called_once_with("hello")


def test_tmp_path(tmp_path, monkeypatch, payload):
    monkeypatch.setenv("APP_ENV", "test")
    target = tmp_path / "out.json"
    target.write_text(json.dumps(payload))
    assert json.loads(target.read_text()) == payload
    assert target.exists() is True


def test_helper_assertion():
    assert_valid({"id": 1})


def assert_valid(obj):
    assert "id" in obj


@pytest.mark.skip(reason="needs the staging database")
def test_skipped_with_reason():
    assert False


def test_nested_helper_return():
    def make():
        return 3

    assert make() == 3
