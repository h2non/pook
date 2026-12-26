from urllib.request import urlopen

import pytest
import urllib3
import requests

import pook
from pook.interceptors import Urllib3Interceptor
from tests.unit.fixtures import BINARY_FILE
from tests.unit.interceptors.base import StandardTests


class TestStandardUrllib3(StandardTests):
    def make_request(self, method, url, content=None, headers=None):
        req_headers = {}
        if headers:
            for header, value in headers:
                if header in req_headers:
                    req_headers[header] += f", {value}"
                else:
                    req_headers[header] = value

        http = urllib3.PoolManager()
        response = http.request(method, url, content, headers=req_headers)
        return response.status, response.data, response.headers

    def read_pieces(self, url, mode, size):
        response = urllib3.PoolManager().request("GET", url, preload_content=False)
        if mode == "partial":
            return [response.read(size), response.read()]
        if mode == "lines":
            return list(response)
        return list(response.stream(size))


class TestStandardRequests(StandardTests):
    def make_request(self, method, url, content=None, headers=None):
        req_headers = {}
        if headers:
            for header, value in headers:
                if header in req_headers:
                    req_headers[header] += f", {value}"
                else:
                    req_headers[header] = value

        response = requests.request(method, url, data=content, headers=req_headers)
        return response.status_code, response.content, response.headers

    def read_pieces(self, url, mode, size):
        response = requests.get(url, stream=True)
        if mode == "partial":
            return [response.raw.read(size), response.raw.read()]
        if mode == "lines":
            return list(response.iter_lines())
        return list(response.iter_content(size))

    @pytest.mark.pook
    def test_multiple_set_cookie_response_headers(self, url_404):
        """Every cookie is set. ``requests`` merges repeated headers in ``headers``."""
        pook.get(url_404).reply(200).header(
            "Set-Cookie", "a=1; Expires=Wed, 21 Oct 2099 07:28:00 GMT; Path=/"
        ).header("set-cookie", "b=2; Path=/")

        response = requests.get(url_404)

        assert response.cookies.get_dict() == {"a": "1", "b": "2"}


@pook.on
def assert_chunked_response(url_404, input_data, expected):
    (pook.get(url_404).reply(201).body(input_data, chunked=True))

    http = urllib3.PoolManager()
    r = http.request("GET", url_404)

    assert r.status == 201

    chunks = list(r.read_chunked())
    assert chunks == expected


def test_chunked_response_list(url_404):
    assert_chunked_response(url_404, ["a", "b", "c"], [b"a", b"b", b"c"])


@pytest.mark.pook
def test_chunked_response_list_is_not_changed(url_404):
    chunks = [b"a", b"b"]
    pook.get(url_404).times(2).reply(200).body(chunks, chunked=True)

    for _ in range(2):
        assert urllib3.PoolManager().request("GET", url_404).read() == b"ab"

    assert chunks == [b"a", b"b"]


def test_chunked_response_str(url_404):
    assert_chunked_response(url_404, "text", [b"text"])


def test_chunked_response_byte(url_404):
    assert_chunked_response(url_404, b"byteman", [b"byteman"])


def test_chunked_response_empty(url_404):
    assert_chunked_response(url_404, "", [])


def test_chunked_response_contains_newline(url_404):
    assert_chunked_response(url_404, "newline\r\n", [b"newline\r\n"])


@pytest.mark.pook
def test_request_headers_are_not_changed(url_404):
    pook.get(url_404).times(2).reply(200)
    headers = {"x-hello": "from pook"}

    urllib3.PoolManager().request("GET", url_404, headers=headers)
    response = requests.get(url_404, headers=headers)

    assert headers == {"x-hello": "from pook"}
    assert "__urllib3_bypass__" not in response.request.headers


@pytest.mark.pook
def test_request_made_while_sending_the_body(url_404, url_headers):
    """Mocks still work for other clients while urllib3 sends a real request."""
    pook.get(url_404).reply(200).body("from pook")
    pook.enable_network()
    received = []

    def body():
        received.append(urlopen(url_404).read())
        yield b"hello"

    urllib3.PoolManager().request("GET", url_headers, body=body())

    assert received == [b"from pook"]


def test_activate_disable():
    original = urllib3.connectionpool.HTTPConnectionPool.urlopen

    interceptor = Urllib3Interceptor(pook.MockEngine)
    interceptor.activate()
    interceptor.disable()

    assert urllib3.connectionpool.HTTPConnectionPool.urlopen == original


@pook.on
def test_binary_body(url_404):
    (pook.get(url_404).reply(200).body(BINARY_FILE))

    http = urllib3.PoolManager()
    r = http.request("GET", url_404)

    assert r.read() == BINARY_FILE


@pook.on
def test_binary_body_chunked(url_404):
    (pook.get(url_404).reply(200).body(BINARY_FILE, chunked=True))

    http = urllib3.PoolManager()
    r = http.request("GET", url_404)

    assert list(r.read_chunked()) == [BINARY_FILE]


@pytest.mark.pook
def test_post_with_headers(url_404):
    mock = pook.post(url_404).header("k", "v").reply(200).mock
    http = urllib3.PoolManager(headers={"k": "v"})
    resp = http.request("POST", url_404)
    assert resp.status == 200
    assert len(mock.matches) == 1


@pytest.mark.pook
def test_sets_version(url_404):
    pook.get(url_404).reply(200)
    http = urllib3.PoolManager()
    resp = http.request("GET", url_404)
    assert resp.status == 200
    assert resp.version == 11
    assert resp.version_string == "HTTP/1.1"
