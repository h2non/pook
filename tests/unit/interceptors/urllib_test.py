from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from http.client import HTTPConnection, HTTPResponse

import pytest

import pook
from tests.unit.interceptors.base import StandardTests


def _read_pieces(response: HTTPResponse, mode, size):
    if mode == "partial":
        return [response.read(size), response.read()]
    if mode == "lines":
        return list(response)
    return list(iter(lambda: response.read(size), b""))


class TestUrllib(StandardTests):
    def make_request(self, method, url, content=None, headers=None):
        req_headers = {}
        if headers:
            for header, value in headers:
                if header in req_headers:
                    req_headers[header] += f", {value}"
                else:
                    req_headers[header] = value

        request = Request(
            url=url,
            method=method,
            data=content,
            headers=req_headers,
        )
        try:
            response: HTTPResponse = urlopen(request)
            return response.status, response.read(), response.headers
        except HTTPError as e:
            return e.code, e.msg

    def read_pieces(self, url, mode, size):
        return _read_pieces(urlopen(url), mode, size)


class TestHttpClient(StandardTests):
    def _get_response(self, method, url, content=None, headers=None):
        parts = urlsplit(url)
        path = parts.path or "/"
        if parts.query:
            path += f"?{parts.query}"

        req_headers = {}
        for header, value in headers or ():
            if header in req_headers:
                req_headers[header] += f", {value}"
            else:
                req_headers[header] = value

        conn = HTTPConnection(parts.hostname or "", parts.port)
        conn.request(method, path, body=content, headers=req_headers)
        return conn.getresponse()

    def make_request(self, method, url, content=None, headers=None):
        response = self._get_response(method, url, content, headers)
        return response.status, response.read(), response.headers

    def read_pieces(self, url, mode, size):
        return _read_pieces(self._get_response("GET", url), mode, size)


@pytest.mark.pook
def test_read_methods():
    """The other methods of a real response work, and the body is read only once."""
    pook.get("http://example.com").reply(200).body("Hello\nfrom pook")
    res = urlopen("http://example.com")

    assert res.readline() == b"Hello\n"
    assert res.peek(4).startswith(b"from")
    buffer = bytearray(4)
    assert res.readinto(buffer) == 4
    assert buffer == b"from"
    assert res.read1(5) == b" pook"
    assert res.read() == b""


@pytest.mark.pook
def test_chunked_response_keeps_chunks():
    """``read1`` and ``peek`` stop at the end of each chunk, as in http.client."""
    pook.get("http://example.com").reply(200).body(
        ["Hello ", "", "from pook"], chunked=True
    )
    res = urlopen("http://example.com")

    assert res.chunked is True
    assert res.peek() == b"Hello "
    assert res.read1() == b"Hello "
    assert res.read1() == b"from pook"
    assert res.read1() == b""


@pytest.mark.pook
def test_urllib_ssl():
    pook.get("https://example.com").reply(200).body("Hello from pook")
    res = urlopen("https://example.com")

    # http.client counts the length down as the body is read
    assert res.length == 15
    assert res.read() == b"Hello from pook"
    assert res.version == 11
    assert res.headers.get("Content-Length") == "15"


@pytest.mark.pook
def test_urllib_clear():
    pook.get("http://example.com").reply(200).body("Hello from pook")
    res = urlopen("http://example.com")

    # http.client counts the length down as the body is read
    assert res.length == 15
    assert res.read() == b"Hello from pook"
    assert res.length == 0
    assert res.version == 11
    assert res.headers.get("Content-Length") == "15"


@pytest.mark.pook
def test_without_body_response_length_is_zero():
    pook.get("http://example.com").reply(200)
    res = urlopen("http://example.com")

    # http.client counts the length down as the body is read
    assert res.length == 0
    assert res.read() == b""
    assert res.version == 11
    assert res.headers.get("Content-Length") == "0"


@pytest.mark.pook
def test_content_length_set_by_mock_is_kept():
    # A HEAD reply announces the size of a body it does not send.
    pook.head("http://example.com").reply(200).header("Content-Length", "100")
    res = urlopen(Request("http://example.com", method="HEAD"))

    assert res.headers.get_all("Content-Length") == ["100"]


@pytest.mark.pook
def test_chunked_response_has_no_content_length():
    pook.get("http://example.com").reply(200).body("Hello from pook", chunked=True)
    res = urlopen("http://example.com")

    assert res.headers.get("Transfer-Encoding") == "chunked"
    assert "Content-Length" not in res.headers
    assert res.length is None
    assert res.read() == b"Hello from pook"
