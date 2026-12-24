import re
from urllib.request import urlopen

import pytest

import pook
from pook.exceptions import PookNoMatches
from pook.matchers.query import QueryMatcher
from pook.request import Request


@pytest.mark.pook(allow_pending_mocks=True)
def test_param_exists_empty_disallowed(url_404):
    pook.get(url_404).param_exists("x").reply(200)

    with pytest.raises(PookNoMatches):
        urlopen(f"{url_404}?x")


@pytest.mark.pook
def test_param_exists_empty_allowed(url_404):
    pook.get(url_404).param_exists("x", allow_empty=True).reply(200)

    res = urlopen(f"{url_404}?x")
    assert res.status == 200


@pytest.mark.parametrize(
    ("expectation", "query"),
    [
        ("x=a&x=b", "x=a&x=b"),
        ({"x": ["a", "b"]}, "x=a&x=b"),
        ({"x": ["a", "b"]}, "x=a&other=1&x=b"),
        ({"x": ["a", "a"]}, "x=a&x=a"),
        ({"x": [re.compile("^a$"), re.compile("^b$")]}, "x=a&x=b"),
        ({"x": ["!!b", "!!a"]}, "x=a&x=b"),
        ({"x": "a"}, "x=a&x=a"),
        ({"x": re.compile("^[ab]$")}, "x=a&x=b"),
    ],
)
def test_repeated_query_values_match(expectation, query):
    request = Request(url=f"http://example.com/?{query}")

    assert QueryMatcher(expectation).match(request)


@pytest.mark.parametrize(
    ("expectation", "query"),
    [
        ({"x": ["a", "b"]}, "x=b&x=a"),
        ({"x": ["a", "b"]}, "x=a"),
        ({"x": ["a", "b"]}, "x=a&x=b&x=c"),
        ({"x": ["a", "b"]}, "x=a&x=c"),
        ({"x": ["a", "a"]}, "x=a"),
        ({"x": ["a"]}, "x=a&x=a"),
        ({"x": [re.compile("^a$"), re.compile("^b$")]}, "x=a&x=c"),
        ({"x": "a"}, "x=a&x=b"),
        ({"x": "!!a"}, "x=a"),
        ({"x": ["!!a", "!!b"]}, "x=a&x=b"),
    ],
)
def test_repeated_query_values_mismatch(expectation, query):
    request = Request(url=f"http://example.com/?{query}")

    with pytest.raises(AssertionError):
        QueryMatcher(expectation).match(request)


def test_repeated_query_values_missing_key():
    request = Request(url="http://example.com/?other=a")

    assert not QueryMatcher({"x": ["a", "b"]}).match(request)


@pytest.mark.pook
def test_params_numeric_value(url_404):
    pook.get(url_404).params({"x": 1}).reply(200)

    res = urlopen(f"{url_404}?x=1")
    assert res.status == 200


@pytest.mark.parametrize(
    ("expectation", "query"),
    [
        ({"x": 1}, "x=1"),
        ({"x": 1.5}, "x=1.5"),
        ({"x": [1, 2]}, "x=1&x=2"),
    ],
)
def test_numeric_query_values_match(expectation, query):
    request = Request(url=f"http://example.com/?{query}")

    assert QueryMatcher(expectation).match(request)


@pytest.mark.parametrize("expectation", [{"cursor": ""}, "cursor="])
@pytest.mark.parametrize(
    "query, matches",
    [
        ("?cursor=", True),
        ("?cursor", True),
        ("", False),
        ("?other=", False),
        ("?cursor=next", False),
    ],
)
def test_blank_query_value(expectation, query, matches):
    request_mock = pook.Mock()
    request_mock.url("http://example.test/")
    request_mock.add_matcher(QueryMatcher(expectation))
    request = Request(url="http://example.test/" + query)
    assert request_mock.matchers.match(request)[0] is matches


@pytest.mark.pook
@pytest.mark.parametrize("query", ["?cursor", "?cursor="])
def test_blank_query_value_request(url_404, query):
    pook.get(url_404).params({"cursor": ""}).reply(200)
    assert urlopen(url_404 + query).status == 200
