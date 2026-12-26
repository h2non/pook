import asyncio
import gzip
import zlib
from unittest import mock

import aiohttp
import pytest

import pook
from tests.unit.fixtures import BINARY_FILE
from tests.unit.interceptors.base import StandardTests

pytestmark = [pytest.mark.pook]


class TestStandardAiohttp(StandardTests):
    is_async = True

    async def amake_request(self, method, url, content=None, headers=None):
        async with aiohttp.ClientSession(loop=self.loop) as session:
            response = await session.request(
                method=method, url=url, data=content, headers=headers
            )
            response_content = await response.read()
            return response.status, response_content, response.headers

    async def aread_pieces(self, url, mode, size):
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as response:
                content = response.content
                if mode == "partial":
                    return [await content.read(size), await content.read()]
                if mode == "lines":
                    return [line async for line in content]
                return [chunk async for chunk in content.iter_chunked(size)]


def _pook_url(url):
    return pook.head(url).reply(200).mock


@pytest.mark.asyncio
async def test_async_with_request(url_404):
    mock = _pook_url(url_404)
    async with aiohttp.ClientSession() as session:
        async with session.head(url_404) as req:
            assert req.status == 200

    assert len(mock.matches) == 1


@pytest.mark.asyncio
async def test_await_request(url_404):
    mock = _pook_url(url_404)
    async with aiohttp.ClientSession() as session:
        req = await session.head(url_404)
        assert req.status == 200

    assert len(mock.matches) == 1


@pytest.mark.asyncio
async def test_text_without_charset(url_404):
    # Regression: a reply with no charset in Content-Type must still decode
    # via aiohttp's fallback resolver rather than a mocked session attribute.
    pook.get(url_404).reply(200).body("ok").mock
    async with aiohttp.ClientSession() as session:
        async with session.get(url_404) as response:
            assert "charset" not in response.headers.get("Content-Type", "")
            assert await response.text() == "ok"


@pytest.mark.asyncio
async def test_binary_body(url_404):
    pook.get(url_404).reply(200).body(BINARY_FILE)
    async with aiohttp.ClientSession() as session:
        req = await session.get(url_404)
        assert await req.read() == BINARY_FILE


@pytest.mark.asyncio
async def test_large_body(url_404):
    """Bodies larger than the stream's buffer limit are returned whole."""
    body = b"0123456789abcdef" * 2**16
    pook.get(url_404).times(2).reply(200).body(body)
    async with aiohttp.ClientSession() as session:
        res = await session.get(url_404)
        assert await res.read() == body

        res = await session.get(url_404)
        chunks = [chunk async for chunk in res.content.iter_chunked(2**16)]
        assert b"".join(chunks) == body
        assert max(map(len, chunks)) <= 2**16


@pytest.mark.asyncio
async def test_chunked_response_keeps_chunks(url_404):
    """``iter_chunks`` returns the chunks as the server sent them."""
    pook.get(url_404).reply(200).body(["Hello ", "", "from pook"], chunked=True)
    async with aiohttp.ClientSession() as session:
        res = await session.get(url_404)
        chunks = [chunk async for chunk in res.content.iter_chunks()]
    assert chunks == [(b"Hello ", True), (b"from pook", True)]


@pytest.mark.parametrize(
    ("encoding", "compress"),
    [("gzip", gzip.compress), ("GZIP", gzip.compress), ("deflate", zlib.compress)],
)
@pytest.mark.parametrize("repeat", [1, 100_000])
@pytest.mark.asyncio
async def test_compressed_body(url_404, encoding, compress, repeat):
    """Compressed bodies are decompressed, unless the session turns that off."""
    body = b"hello from pook" * repeat
    pook.get(url_404).times(2).reply(200).header("Content-Encoding", encoding).body(
        compress(body)
    )

    async with aiohttp.ClientSession() as session:
        async with session.get(url_404) as response:
            assert await response.read() == body

    async with aiohttp.ClientSession(auto_decompress=False) as session:
        async with session.get(url_404) as response:
            assert await response.read() == compress(body)


@pytest.mark.asyncio
async def test_compressed_chunked_response(url_404):
    compressed = gzip.compress(b"hello from pook")
    pook.get(url_404).reply(200).headers(
        {"Content-Encoding": "gzip", "Transfer-Encoding": "chunked"}
    ).body([compressed[:12], compressed[12:]])

    async with aiohttp.ClientSession() as session:
        async with session.get(url_404) as response:
            assert await response.text() == "hello from pook"


@pytest.mark.asyncio
async def test_invalid_compressed_body(url_404):
    """The error is raised when the body is read, as for a real response."""
    pook.get(url_404).reply(200).header("Content-Encoding", "gzip").body("not gzip")

    async with aiohttp.ClientSession() as session:
        async with session.get(url_404) as response:
            with pytest.raises(aiohttp.ClientPayloadError, match="gzip"):
                await response.read()


@pytest.mark.asyncio
async def test_unknown_content_encoding(url_404):
    pook.get(url_404).reply(200).header("Content-Encoding", "identity").body("hello")

    async with aiohttp.ClientSession() as session:
        async with session.get(url_404) as response:
            assert await response.read() == b"hello"


@pytest.mark.asyncio
async def test_read_after_release(url_404):
    """An unread body can't be read after the response is released."""
    pook.get(url_404).reply(200).body("hello from pook")
    async with aiohttp.ClientSession() as session:
        async with session.get(url_404) as res:
            pass
        with pytest.raises(aiohttp.ClientConnectionError):
            await res.read()


@pytest.mark.asyncio
async def test_read_again_after_release(url_404):
    """aiohttp keeps a body that was read before the response is released."""
    pook.get(url_404).reply(200).body("hello from pook")
    async with aiohttp.ClientSession() as session:
        async with session.get(url_404) as res:
            await res.read()
        assert await res.text() == "hello from pook"


@pytest.mark.asyncio
async def test_request_tracing(url_404):
    """Mocked requests still run aiohttp's tracing hooks."""
    pook.get(url_404).reply(200)
    on_start = mock.AsyncMock()
    on_end = mock.AsyncMock()
    trace_config = aiohttp.TraceConfig()
    trace_config.on_request_start.append(on_start)
    trace_config.on_request_end.append(on_end)

    async with aiohttp.ClientSession(trace_configs=[trace_config]) as session:
        async with session.get(url_404) as res:
            assert res.status == 200

    on_start.assert_awaited_once()
    on_end.assert_awaited_once()
    # The end hook receives the mocked response
    assert on_end.await_args_list[0].args[2].response is res


@pytest.mark.asyncio
async def test_json_matcher_json_payload(url_404):
    payload = {"foo": "bar"}
    pook.post(url_404).json(payload).reply(200).body(BINARY_FILE)
    async with aiohttp.ClientSession() as session:
        req = await session.post(url_404, json=payload)
        assert await req.read() == BINARY_FILE


@pytest.mark.asyncio
async def test_client_base_url(local_responder):
    """Client base url should be matched."""
    pook.get(local_responder + "/status/404").reply(200).body("hello from pook")
    async with aiohttp.ClientSession(base_url=local_responder.url) as session:
        res = await session.get("/status/404")
        assert res.status == 200
        assert await res.read() == b"hello from pook"


@pytest.mark.asyncio
async def test_client_headers(local_responder):
    """Headers set on the client should be matched."""
    pook.get(local_responder + "/status/404").header("x-pook", "hello").reply(200).body(
        "hello from pook"
    )
    async with aiohttp.ClientSession(headers={"x-pook": "hello"}) as session:
        res = await session.get(local_responder + "/status/404")
        assert res.status == 200
        assert await res.read() == b"hello from pook"


@pytest.mark.asyncio
async def test_client_headers_merged(local_responder):
    """Headers set on the client should be matched even if request-specific headers are sent."""
    pook.get(local_responder + "/status/404").header("x-pook", "hello").reply(200).body(
        "hello from pook"
    )
    async with aiohttp.ClientSession(headers={"x-pook": "hello"}) as session:
        res = await session.get(
            local_responder + "/status/404", headers={"x-pook-secondary": "xyz"}
        )
        assert res.status == 200
        assert await res.read() == b"hello from pook"


@pytest.mark.asyncio
async def test_client_auth_merged(local_responder):
    """Auth headers set on the client should be matched"""
    pook.get(local_responder + "/status/404").header(
        "Authorization", "Basic dXNlcjpwYXNzd29yZA=="
    ).reply(200).body("hello from pook")
    async with aiohttp.ClientSession(
        auth=aiohttp.BasicAuth("user", "password")
    ) as session:
        res = await session.get(
            local_responder + "/status/404", headers={"x-pook-secondary": "xyz"}
        )
        assert res.status == 200
        assert await res.read() == b"hello from pook"


@pytest.mark.asyncio
async def test_client_headers_both_session_and_request(local_responder):
    """Headers should be matchable from both the session and request in the same matcher"""
    pook.get(local_responder + "/status/404").header("x-pook-session", "hello").header(
        "x-pook-request", "hey"
    ).reply(200).body("hello from pook")
    async with aiohttp.ClientSession(headers={"x-pook-session": "hello"}) as session:
        res = await session.get(
            local_responder + "/status/404", headers={"x-pook-request": "hey"}
        )
        assert res.status == 200
        assert await res.read() == b"hello from pook"


@pytest.mark.asyncio
async def test_client_params_dict(local_responder):
    """ "Params using dict"""
    pook.get(local_responder + "/status/404").reply(200)
    async with aiohttp.ClientSession(base_url=local_responder.url) as session:
        res = await session.get("/status/404", params={"key": "value"})
        assert res.status == 200
        assert res.url.query.get("key") == "value"
        assert res.url.query.getall("key") == ["value"]


@pytest.mark.asyncio
async def test_client_params_tuple_of_tuple(local_responder):
    """ "Params using tuple of tuple for multiple parameter key usage"""
    pook.get(local_responder + "/status/404").reply(200)
    async with aiohttp.ClientSession(base_url=local_responder.url) as session:
        res = await session.get(
            "/status/404", params=(("key", "value"), ("key", "another-value"))
        )
        assert res.status == 200
        assert res.url.query.get("key") == "value"
        assert res.url.query.getall("key") == ["value", "another-value"]


@pytest.mark.asyncio
async def test_delay(url_404):
    pook.get(url_404).delay(300).reply(200)
    with mock.patch("asyncio.sleep", new=mock.AsyncMock()) as sleep:
        async with aiohttp.ClientSession() as session:
            async with session.get(url_404) as res:
                assert res.status == 200
    sleep.assert_awaited_once_with(0.3)


@pytest.mark.asyncio
async def test_delay_trips_client_timeout(url_404):
    pook.get(url_404).delay(500).reply(200)
    timeout = aiohttp.ClientTimeout(total=0.05)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        with pytest.raises(asyncio.TimeoutError):
            await session.get(url_404)


# A hostname, because aiohttp ignores cookies from IP addresses by default
COOKIE_URL = "http://pook.test/"


@pytest.mark.asyncio
async def test_response_cookies():
    """Cookies are available on the response and stored in the session's cookie jar."""
    pook.get(COOKIE_URL).reply(200).header(
        "Set-Cookie", "a=1; Expires=Wed, 21 Oct 2099 07:28:00 GMT; Path=/"
    ).header("Set-Cookie", "b=2; Path=/")

    async with aiohttp.ClientSession() as session:
        async with session.get(COOKIE_URL) as res:
            assert {k: v.value for k, v in res.cookies.items()} == {"a": "1", "b": "2"}
        assert {c.key: c.value for c in session.cookie_jar} == {"a": "1", "b": "2"}


@pytest.mark.asyncio
async def test_response_cookies_sent_on_next_request():
    pook.get(COOKIE_URL).reply(200).header("Set-Cookie", "a=1; Path=/")
    pook.post(COOKIE_URL).header("Cookie", "a=1").reply(204)

    async with aiohttp.ClientSession() as session:
        await session.get(COOKIE_URL)
        res = await session.post(COOKIE_URL)
        assert res.status == 204
