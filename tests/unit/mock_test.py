import itertools
import json
import re
from textwrap import dedent
from urllib.request import urlopen

import pytest
import requests

import pook
from pook.exceptions import PookNoMatches
from pook.mock import Mock
from pook.request import Request
from tests.unit.fixtures import BINARY_FILE, BINARY_FILE_PATH


@pytest.fixture
def mock():
    return Mock()


def matcher(mock):
    return mock.matchers[0]


def test_mock_url(mock):
    mock.url("http://google.es")
    assert str(matcher(mock)) == "http://google.es"


@pytest.mark.parametrize(
    ("param_kwargs", "query_string"),
    (
        pytest.param({"params": {"x": "1"}}, "?x=1", id="params"),
        pytest.param(
            {"param": ("y", "pook")},
            "?y=pook",
            marks=pytest.mark.xfail(
                condition=True,
                reason="Constructor does not correctly handle multi-argument methods from kwargs",
            ),
            id="param",
        ),
        pytest.param(
            {"param_exists": "z"},
            "?z",
            marks=pytest.mark.xfail(
                condition=True,
                reason="Constructor does not have a method for passing `allow_empty` to `param_exists`",
            ),
            id="param_exists_empty_on_request",
        ),
        pytest.param(
            {"param_exists": "z"},
            "?z=123",
            id="param_exists_has_value",
        ),
    ),
)
def test_mock_constructor(param_kwargs, query_string, url_404):
    # Should not raise
    mock = Mock(
        url=url_404,
        reply_status=200,
        response_json={"hello": "from pook"},
        **param_kwargs,
    )

    with pook.use():
        pook.engine().add_mock(mock)
        res = urlopen(f"{url_404}{query_string}")
        assert res.status == 200
        assert json.loads(res.read()) == {"hello": "from pook"}


@pytest.mark.parametrize(
    "expected, matching, other",
    (
        ({}, {}, {"method": "POST"}),
        ({"method": "POST"}, {"method": "POST"}, {}),
        ({"headers": {"X-Foo": "bar"}}, {"headers": {"X-Foo": "bar"}}, {}),
        (
            {"headers": {"X-Foo": re.compile("^b")}},
            {"headers": {"X-Foo": "bar"}},
            {"headers": {"X-Foo": "foo"}},
        ),
        ({"body": "foo"}, {"body": "foo"}, {"body": "bar"}),
        (
            {"json": {"a": 1, "b": 2}},
            {"body": '{"b":2,"a":1}'},
            {"body": '{"a":1}'},
        ),
        ({"xml": "<a>1</a>"}, {"body": "<a> 1 </a>"}, {"body": "<a>2</a>"}),
    ),
    ids=("url", "method", "headers", "regex", "body", "json", "xml"),
)
def test_mock_request(expected, matching, other, url_404):
    mock = Mock(request=Request(url=url_404, **expected))

    assert mock.match(Request(url=url_404, **matching))[0]
    assert not mock.match(Request(url=url_404, **other))[0]
    assert not mock.match(Request(url=f"{url_404}/other", **matching))[0]


def test_mock_request_query(url_404):
    mock = Mock(request=Request(url=url_404, query="a=1"))

    assert mock.match(Request(url=f"{url_404}?a=1&b=2"))[0]
    assert not mock.match(Request(url=f"{url_404}?a=2"))[0]


def test_mock_request_with_other_arguments(url_404):
    request = Request(headers={"X-Foo": "bar"})

    with pook.use():
        pook.post(url_404, request=request, reply=201)
        pook.mock(request=Request(url=url_404), reply=202)

        assert requests.post(url_404, headers={"X-Foo": "bar"}).status_code == 201
        assert requests.get(url_404).status_code == 202

    # The mock doesn't change the given request
    assert request.method == "GET"
    assert request.url is None


def test_mock_invalid_request():
    with pytest.raises(TypeError, match="must be instance of pook.Request"):
        Mock(request={"url": "http://foo.com"})


@pytest.mark.parametrize(
    "params, req_params, expected",
    [
        ({}, "", (True, [])),
        (
            {},
            "?foo=bar",
            (True, []),
        ),
        (
            {},
            "?foo=bar&baz=qux",
            (True, []),
        ),
        (
            {},
            "?baz=qux",
            (True, []),
        ),
        (
            {"foo": "bar"},
            "",
            (False, []),
        ),
        (
            {"foo": "bar"},
            "?foo=bar",
            (True, []),
        ),
        (
            {"foo": "bar"},
            "?foo=bar&baz=qux",
            (True, []),
        ),
        (
            {"foo": "bar"},
            "?baz=qux",
            (False, []),
        ),
    ],
)
def test_mock_params(url_404, params, req_params, expected, mock):
    mock.url(url_404)
    if params:
        mock.params(params)
    req = Request(url=f"{url_404}{req_params}")
    assert mock.matchers.match(req) == expected


def test_new_response(mock):
    assert mock.reply() != mock.reply(new_response=True, json={})


def test_times(mock, url_404):
    mock.url(url_404)
    mock.times(2)

    req = Request(url=url_404)

    assert mock.match(req) == (True, [])
    assert mock.match(req) == (True, [])
    matches, errors = mock.match(req)
    assert not matches
    assert len(errors) == 1
    assert "Mock matches request but is expired." in errors[0]
    assert repr(mock) in errors[0]


@pytest.mark.pook
def test_times_integrated(url_404):
    pook.get(url_404).times(2).reply(200).body("hello from pook")

    res = urlopen(url_404)
    assert res.read() == b"hello from pook"

    res = urlopen(url_404)
    assert res.read() == b"hello from pook"

    with pytest.raises(PookNoMatches, match="Mock matches request but is expired."):
        urlopen(url_404)


def test_file_matches(local_responder, mock):
    mock.file(BINARY_FILE_PATH)

    req = Request(
        url=local_responder.url,
        body=BINARY_FILE,
    )

    assert mock.match(req) == (True, [])


def test_file_not_matches(local_responder, mock):
    mock.file(BINARY_FILE_PATH)

    req = Request(
        url=local_responder.url,
        body=b"not the binary file you're looking for!",
    )

    matches, errors = mock.match(req)
    assert not matches
    assert len(errors) == 1
    assert errors[0].startswith("BodyMatcher")


@pytest.mark.parametrize(
    "mock_body, request_body",
    # Both sides will always match, regardless of str/bytes
    list(itertools.product((b"hello", "hello"), (b"hello", "hello"))),
)
def test_body_matches(local_responder, mock, mock_body, request_body):
    mock.body(mock_body)
    req = Request(url=local_responder.url, body=request_body)

    assert mock.match(req) == (True, [])


@pytest.mark.parametrize(
    "mock_body, request_body",
    # Neither left nor right side will ever match due to differing contents
    list(itertools.product((b"bytes", "str"), (b"hello bytes", "hello str"))),
)
def test_body_not_matches(local_responder, mock, mock_body, request_body):
    mock.body(mock_body)
    req = Request(url=local_responder.url, body=request_body)

    matches, errors = mock.match(req)
    assert not matches
    assert len(errors) == 1
    assert errors[0].startswith("BodyMatcher: ")


def test_body_matches_string_regex(local_responder, mock):
    mock.body(re.compile(r"hello, me!"))
    req = Request(
        url=local_responder.url,
        body="This is a big sentence... hello, me! wow, another part",
    )

    assert mock.match(req) == (True, [])


def test_body_matches_string_regex_non_utf8_bytes(local_responder, mock):
    mock.body(re.compile(r"hello, me!"))
    req = Request(
        url=local_responder.url,
        body=b"\x80\xffhello, me!\xfe",
    )

    assert mock.match(req) == (True, [])


def test_body_not_matches_string_regex_non_utf8_bytes(local_responder, mock):
    mock.body(re.compile(r"missing"))
    req = Request(
        url=local_responder.url,
        body=b"\x80\xffhello, me!\xfe",
    )

    matched, errors = mock.match(req)
    assert not matched
    assert len(errors) == 1
    assert "Regex didn't match" in errors[0]


@pytest.mark.pook
def test_body_string_regex_non_utf8_bytes_integrated(url_404):
    pook.post(url_404).body(re.compile(r"filename=report\.pdf")).reply(200).body("ok")

    res = requests.post(url_404, data=b"filename=report.pdf\r\n\x80\xff\xfe")
    assert res.status_code == 200
    assert res.text == "ok"


def test_body_matches_bytes_regex(local_responder, mock):
    mock.body(re.compile(rb"hello, me!"))
    req = Request(
        url=local_responder.url,
        body="This is a big sentence... hello, me! wow, another part",
    )

    assert mock.match(req) == (True, [])


def test_xml_matches(local_responder, mock):
    xml = dedent(
        """
        <?xml version="1.0"?>

        <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
            <dc:title>A pook test for XML!</dc:title>
        </metadata>
        """
    ).strip()
    mock.xml(xml)

    req = Request(
        url=local_responder.url,
        xml=xml,
    )

    assert mock.match(req) == (True, [])


def test_xml_not_matches(local_responder, mock):
    xml = dedent(
        """
        <?xml version="1.0"?>

        <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
            <dc:title>A pook test for XML!</dc:title>
        </metadata>
        """
    ).strip()
    mock.xml(xml)

    req = Request(
        url=local_responder.url,
        xml=xml.replace("A pook test for XML!", "Not this one!"),
    )

    matches, errors = mock.match(req)
    assert not matches
    assert len(errors) == 1
    assert errors[0].startswith("XMLMatcher:")


@pytest.fixture
def inactive_engine():
    with pook.use():
        pook.disable()
        yield pook.engine()


def test_added_mock_as_context_manager(inactive_engine, url_404):
    mock = Mock(url=url_404, reply=200)
    inactive_engine.add_mock(mock)

    with mock:
        assert urlopen(url_404).status == 200

    assert mock.calls == 1
    assert not inactive_engine.active


def test_added_mock_as_decorator(inactive_engine, url_404):
    mock = Mock(url=url_404, reply=200)
    inactive_engine.add_mock(mock)

    @mock
    def fetch():
        return urlopen(url_404).status

    assert fetch() == 200
    assert not inactive_engine.active
    assert inactive_engine.mocks == []


def test_unregistered_mock_as_context_manager_raises(mock):
    with pytest.raises(RuntimeError, match="isn't registered with an engine"):
        with mock:
            pass


def test_unregistered_mock_as_decorator_raises(mock):
    with pytest.raises(RuntimeError, match="isn't registered with an engine"):

        @mock
        def fetch():
            pass
