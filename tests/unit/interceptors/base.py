import asyncio
from collections.abc import Sequence
import json
from typing import Literal, Mapping, Optional, Tuple

import pytest

import pook
from pook.exceptions import PookNoMatches


PIECES_BODY = b"first line\nsecond line\n\nlast line"

ReadMode = Literal["partial", "lines", "chunks"]


class StandardTests:
    is_async: bool = False
    loop: asyncio.AbstractEventLoop

    async def amake_request(
        self,
        method: str,
        url: str,
        content: Optional[bytes] = None,
        headers: Optional[Sequence[tuple[str, str]]] = None,
    ) -> Tuple[int, Optional[bytes], Mapping[str, str]]:
        raise NotImplementedError(
            "Sub-classes for async transports must implement `amake_request`"
        )

    def make_request(
        self,
        method: str,
        url: str,
        content: Optional[bytes] = None,
        headers: Optional[Sequence[tuple[str, str]]] = None,
    ) -> Tuple[int, Optional[bytes], Mapping[str, str]]:
        if self.is_async:
            return self.loop.run_until_complete(
                self.amake_request(method, url, content, headers)
            )

        raise NotImplementedError("Sub-classes must implement `make_request`")

    async def aread_pieces(self, url: str, mode: ReadMode, size: int) -> list[bytes]:
        raise NotImplementedError(
            "Sub-classes for async transports must implement `aread_pieces`"
        )

    def read_pieces(self, url: str, mode: ReadMode, size: int) -> list[bytes]:
        """
        GET ``url`` and return the pieces its body was read in.

        - ``partial``: a read of ``size`` bytes, then a read of the rest
        - ``lines``: one piece for each line, with or without its line ending
        - ``chunks``: the client's iterator over chunks of up to ``size`` bytes
        """
        if self.is_async:
            return self.loop.run_until_complete(self.aread_pieces(url, mode, size))

        raise NotImplementedError("Sub-classes must implement `read_pieces`")

    @pytest.fixture(autouse=True, scope="class")
    def _loop(self, request):
        if self.is_async:
            request.cls.loop = asyncio.new_event_loop()
            yield
            request.cls.loop.close()
        else:
            yield

    @pytest.mark.pook
    def test_activate_deactivate(self, url_404):
        """Deactivating pook allows requests to go through."""
        pook.get(url_404).reply(200).body("hello from pook")

        status, body, *_ = self.make_request("GET", url_404)

        assert status == 200
        assert body == b"hello from pook"

        pook.disable()

        status, body, *_ = self.make_request("GET", url_404)

        assert status == 404

    @pytest.mark.pook(allow_pending_mocks=True)
    def test_network_mode(self, url_404, url_500):
        """Enabling network mode allows requests to pass through even if no mock is matched."""
        pook.get(url_404).reply(200).body("hello from pook")
        pook.enable_network()

        # Avoid matching the mocks
        status, *_ = self.make_request("POST", url_500)

        assert status == 500

        mocked_status, mocked_body, *_ = self.make_request("GET", url_404)

        assert mocked_status == 200
        assert mocked_body == b"hello from pook"

    @pytest.mark.pook(allow_pending_mocks=True)
    def test_network_mode_headers(self, url_404, url_headers):
        """Requests that pass through are sent with the same headers as without pook."""
        headers = [("x-hello", "from pook")]
        pook.get(url_404).reply(200)
        pook.enable_network()

        _, body, *_ = self.make_request("GET", url_headers, headers=headers)

        pook.disable()

        _, expected, *_ = self.make_request("GET", url_headers, headers=headers)

        assert body and expected
        assert json.loads(body) == json.loads(expected)

    @pytest.mark.pook(allow_pending_mocks=True)
    def test_network_mode_hostname(self, url_401):
        example_com = "http://example.com"
        pook.get(example_com).header("x-pook", "1").reply(200).body("hello from pook")
        # httpbin runs on loopback
        pook.enable_network("127.0.0.1")

        httpbin_status, *_ = self.make_request("GET", url_401)

        # network is enabled for httpbin hostname so it goes through
        assert httpbin_status == 401

        with pytest.raises(PookNoMatches):
            # Make the request without query params to avoid matching the mock
            # which should raise a no match exception, as network mode is not enabled
            # for example.com hostname
            self.make_request("GET", example_com)

        # this matches the mock on the header, so gets 200 with the hello from pook body
        example_status, body, *_ = self.make_request(
            "GET", example_com, headers=[("x-pook", "1")]
        )

        assert example_status == 200
        assert body == b"hello from pook"

    @pytest.mark.pook(allow_pending_mocks=True)
    def test_multiple_network_filters(self, url_401):
        """When multiple network filters are added, only one is required to match for the
        request to be allowed through the network."""

        def has_x_header(request: pook.Request):
            return request.headers.get("x-pook") == "x"

        def has_y_header(request: pook.Request):
            return request.headers.get("x-pook") == "y"

        pook.enable_network()

        pook.use_network_filter(has_x_header, has_y_header)

        pook.get(url_401).header("x-pook", "z").reply(200).body("hello from pook")

        # Network filter matches, so request is allowed despite not matching a mock
        x_status, *_ = self.make_request("GET", url_401, headers=[("x-pook", "x")])
        assert x_status == 401

        # Network filter matches, so request is allowed despite not matching a mock
        y_status, *_ = self.make_request("GET", url_401, headers=[("x-pook", "y")])
        assert y_status == 401

        # Mock matches, so the response is mocked
        z_status, z_body, *_ = self.make_request(
            "GET", url_401, headers=[("x-pook", "z")]
        )
        assert z_status == 200
        assert z_body == b"hello from pook"

    @pytest.mark.pook
    @pytest.mark.parametrize("use_params", [False, True])
    def test_repeated_query_params(self, url_404, use_params):
        if use_params:
            pook.get(url_404).params({"x": ["a", "b"]}).reply(200)
        else:
            pook.get(f"{url_404}?x=a&x=b").reply(200)

        status, *_ = self.make_request("GET", f"{url_404}?x=a&x=b")

        assert status == 200
        assert pook.isdone()

    @pytest.mark.pook
    def test_json_request(self, url_404):
        """JSON request bodies are correctly matched."""
        json_request = {"hello": "json-request"}
        pook.get(url_404).json(json_request).reply(200).body("hello from pook")

        status, body, *_ = self.make_request(
            "GET", url_404, json.dumps(json_request).encode()
        )

        assert status == 200
        assert body == b"hello from pook"

    @pytest.mark.pook
    def test_json_response(self, url_404):
        """JSON responses are correctly mocked."""
        json_response = {"hello": "json-request"}
        pook.get(url_404).reply(200).json(json_response)

        status, body, *_ = self.make_request("GET", url_404)

        assert status == 200
        assert body
        assert json.loads(body) == json_response

    @pytest.mark.pook
    def test_json_request_and_response(self, url_404):
        """JSON requests and responses do not interfere with each other."""
        json_request = {"id": "123abc"}
        json_response = {"title": "123abc title"}
        pook.get(url_404).json(json_request).reply(200).json(json_response)

        status, body, *_ = self.make_request(
            "GET", url_404, content=json.dumps(json_request).encode()
        )

        assert status == 200
        assert body
        assert json.loads(body) == json_response

    @pytest.mark.pook
    def test_header_sent(self, url_404):
        """Sent headers can be matched."""
        headers = [("x-hello", "from pook")]
        pook.get(url_404).header("x-hello", "from pook").reply(200).body(
            "hello from pook"
        )

        status, body, _ = self.make_request("GET", url_404, headers=headers)

        assert status == 200
        assert body == b"hello from pook"

    @pytest.mark.pook
    def test_mocked_response_headers(self, url_404):
        """Mocked response headers are appropriately returned."""
        pook.get(url_404).reply(200).header("x-hello", "from pook")

        status, _, headers = self.make_request("GET", url_404)

        assert status == 200
        assert headers["x-hello"] == "from pook"

    @pytest.mark.pook
    def test_mutli_value_headers(self, url_404):
        """Multi-value headers can be matched."""
        match_headers = [("x-hello", "from pook"), ("x-hello", "another time")]
        pook.get(url_404).header("x-hello", "from pook, another time").reply(200)

        status, *_ = self.make_request("GET", url_404, headers=match_headers)

        assert status == 200

    @pytest.mark.pook
    def test_mutli_value_response_headers(self, url_404):
        """Multi-value response headers can be mocked."""
        pook.get(url_404).reply(200).header("x-hello", "from pook").header(
            "x-hello", "another time"
        )

        status, _, headers = self.make_request("GET", url_404)

        assert status == 200
        assert headers["x-hello"] == "from pook, another time"

    @pytest.mark.pook
    def test_multiple_set_cookie_response_headers(self, url_404):
        """``Set-Cookie`` headers are not merged, because cookies can contain commas."""
        cookies = [
            "a=1; Expires=Wed, 21 Oct 2099 07:28:00 GMT; Path=/",
            "b=2; Path=/",
        ]
        pook.get(url_404).reply(200).header("Set-Cookie", cookies[0]).header(
            "set-cookie", cookies[1]
        )

        status, _, headers = self.make_request("GET", url_404)

        assert status == 200
        # httpx merges repeated headers in ``items``
        items = getattr(headers, "multi_items", headers.items)()
        assert [v for k, v in items if k.lower() == "set-cookie"] == cookies

    @pytest.mark.pook(allow_pending_mocks=True)
    def test_unmatched_headers_none_sent(self, url_404):
        """Header matching will run, but not match, on requests that send no headers."""
        pook.get(url_404).header("x-hello", "from pook").reply(200)

        with pytest.raises(PookNoMatches):
            self.make_request("GET", url_404)

    @pytest.fixture(params=["plain", "chunked", "chunked list"])
    def pieces_url(self, request, url_404):
        """URL of a mock that replies with ``PIECES_BODY``."""
        body: bytes | list[bytes] = PIECES_BODY
        if request.param == "chunked list":
            # Split in the middle of a line
            body = [PIECES_BODY[:15], PIECES_BODY[15:]]
        pook.get(url_404).reply(200).body(body, chunked=request.param != "plain")
        return url_404

    @pytest.mark.pook
    def test_read_full(self, pieces_url):
        """The whole body can be read at once."""
        status, body, *_ = self.make_request("GET", pieces_url)

        assert status == 200
        assert body == PIECES_BODY

    @pytest.mark.pook
    def test_read_partial(self, pieces_url):
        """Reading some of the body leaves the rest to be read later."""
        pieces = self.read_pieces(pieces_url, "partial", 4)

        assert pieces == [PIECES_BODY[:4], PIECES_BODY[4:]]

    @pytest.mark.pook
    def test_read_lines(self, pieces_url):
        """The body can be iterated over by line."""
        pieces = self.read_pieces(pieces_url, "lines", 4)

        assert [line.rstrip(b"\n") for line in pieces] == PIECES_BODY.split(b"\n")

    @pytest.mark.pook
    def test_read_chunks(self, pieces_url):
        """The body can be iterated over in chunks of a limited size."""
        pieces = self.read_pieces(pieces_url, "chunks", 4)

        assert b"".join(pieces) == PIECES_BODY
        assert all(0 < len(piece) <= 4 for piece in pieces)
