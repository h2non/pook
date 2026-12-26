import json

import pytest

from pook.mock import Mock
from pook.request import Request


@pytest.mark.parametrize(
    "expected, actual, matches",
    [
        ({"id": 1}, {"id": 1, "extra": "ignored"}, True),
        ({"id": 1, "status": "a"}, {"id": 1, "status": "a", "extra": 2}, True),
        ({"id": 1, "status": "a"}, {"id": 1, "extra": 2}, False),
        ({"details": {"id": 1}}, {"details": {"id": 1, "extra": 2}}, True),
        ({"details": {"id": 1}}, {"details": {"extra": 2}}, False),
        ({"id": 1}, {"id": 2}, False),
        ({"id": 1}, {"id": True}, False),
        ({"id": True}, {"id": 1}, False),
        ({"id": 1}, {"id": 1.0}, False),
        ({"value": None}, {"value": None, "extra": 1}, True),
        ({"value": None}, {"extra": 1}, False),
        ({"items": [1, 2]}, {"items": [1, 2], "extra": 3}, True),
        ({"items": [1, 2]}, {"items": [2, 1]}, False),
        ({"items": [1]}, {"items": [1, 2]}, False),
        ({"items": [{"id": 1}]}, {"items": [{"id": 1, "extra": 2}]}, False),
        ([1, 2], [1, 2], True),
        ([1], [1, 2], False),
        ({}, {"id": 1}, True),
        ({}, [], False),
        ({"id": 1}, [1], False),
    ],
)
def test_json_object_subset(expected, actual, matches):
    mock = Mock().json(expected, subset=True)
    result, errors = mock.match(Request(json=actual))
    assert result is matches
    assert bool(errors) is not matches


def test_json_subset_accepts_json_string_expectation():
    mock = Mock().json('{"id": 1}', subset=True)
    assert mock.match(Request(json={"id": 1, "extra": 2})) == (True, [])


def test_json_subset_rejects_non_json_body():
    mock = Mock().json({"id": 1}, subset=True)
    matched, errors = mock.match(Request(body="plain text"))
    assert not matched
    assert errors[0].startswith("JSONMatcher: ")


@pytest.mark.parametrize("kwargs", [{}, {"subset": False}])
def test_json_exact_matching_is_still_the_default(kwargs):
    mock = Mock().json({"id": 1}, **kwargs)
    assert mock.match(Request(json={"id": 1})) == (True, [])
    assert not mock.match(Request(json={"id": 1, "extra": 2}))[0]
    assert not mock.match(Request(body=json.dumps({"id": True})))[0]


@pytest.mark.parametrize("subset", [False, True])
@pytest.mark.parametrize("empty, other", [({}, []), ([], {}), (None, {}), (0, 1)])
def test_json_matches_empty_values(empty, other, subset):
    mock = Mock().json(empty, subset=subset)
    assert mock.match(Request(json=empty)) == (True, [])
    assert not mock.match(Request(json=other))[0]
    assert not mock.match(Request())[0]


@pytest.mark.parametrize("empty, type", [({}, "object"), ([], "array"), (0, "number")])
def test_jsonschema_validates_empty_values(empty, type):
    assert Mock().jsonschema({"type": type}).match(Request(json=empty)) == (True, [])
    assert not Mock().jsonschema({"type": "string"}).match(Request(json=empty))[0]
    assert not Mock().jsonschema({"type": type}).match(Request())[0]
