import asyncio
import inspect
import warnings
from http.client import responses as http_reasons
from typing import Callable, Optional, Union
from unittest import mock
from urllib.parse import urlunparse

import aiohttp
from aiohttp import compression_utils
from aiohttp.helpers import TimerNoop
from aiohttp.http_exceptions import ContentEncodingError
from aiohttp.http_parser import DeflateBuffer
from aiohttp.streams import EmptyStreamReader, StreamReader

from pook.request import Request
from pook.interceptors.base import BaseInterceptor

import multidict
import yarl

RESPONSE_CLASS = "ClientResponse"
RESPONSE_PATH = "aiohttp.client_reqrep"

# The encodings that aiohttp decompresses, other values are ignored
COMPRESSIONS = {"gzip", "deflate", "br"}
if hasattr(compression_utils, "ZSTDDecompressor"):
    COMPRESSIONS.add("zstd")


class AIOHTTPInterceptor(BaseInterceptor):
    # Implements aiohttp.ClientMiddlewareType
    async def __call__(
        self, request: aiohttp.ClientRequest, handler: Callable
    ) -> aiohttp.ClientResponse:
        req = Request(
            method=request.method,
            headers=request.headers.items(),
            body=await _read_body(request.body),
            url=str(request.url),
        )

        mock = self.engine.match(req)

        # If cannot match any mock, run real HTTP request if networking
        # or silent model are enabled, otherwise this statement won't
        # be reached (an exception will be raised before).
        if not mock:
            return await handler(request)

        if mock._delay:
            await asyncio.sleep(mock._delay / 1000)

        # Shortcut to mock response
        res = mock._response

        # Aggregate headers as list of tuples for interface compatibility
        headers = list(res._headers.iterlines())

        # Create mock equivalent HTTP response
        _res = HTTPResponse(request.session, req.method, self._url(urlunparse(req.url)))

        # response status
        _res.version = aiohttp.HttpVersion(1, 1)
        _res.status = res._status
        _res.reason = http_reasons.get(res._status)

        # Add response headers
        _res._raw_headers = tuple(
            [(bytes(k, "utf-8"), bytes(v, "utf-8")) for k, v in headers]
        )
        _res._headers = multidict.CIMultiDictProxy(multidict.CIMultiDict(headers))
        _set_cookies(_res)

        if res._body:
            transfer_encoding = _res.headers.get("Transfer-Encoding", "")
            compression = _res.headers.get("Content-Encoding", "").lower()
            if compression not in COMPRESSIONS or not request.session.auto_decompress:
                compression = None
            _res.content = SimpleContent(
                res._body,
                chunked=transfer_encoding.lower() == "chunked",
                compression=compression,
            )
        else:
            # Define `_content` attribute with an empty string to
            # force do not read from stream (which won't exists)
            _res.content = EmptyStreamReader()

        # Return response based on mock definition
        return _res

    def _url(self, url) -> yarl.URL:
        return yarl.URL(url)

    def activate(self) -> None:
        def _request(session, *args, **kwargs):
            request_middlewares = kwargs.get("middlewares", ())
            kwargs["middlewares"] = request_middlewares + (self,)
            return super_request(session, *args, **kwargs)

        try:
            # Patch ClientSession init to append this interceptor as an aiohttp
            # middleware to all session's middlewares
            patcher = mock.patch("aiohttp.client.ClientSession._request", _request)
            super_request = patcher.get_original()[0]
            # Start patching function calls
            patcher.start()
        except Exception:
            # Exceptions may accur due to missing package
            # Ignore all the exceptions for now
            pass
        else:
            self.patchers.append(patcher)

    def disable(self) -> None:
        """
        Disables the traffic interceptor.
        This method must be implemented by any interceptor.
        """
        for patch in self.patchers:
            patch.stop()


async def _read_body(body: Union[aiohttp.payload.Payload, bytes]) -> Optional[bytes]:
    """
    Returns the request body as bytes for matching.

    aiohttp wraps every request body in a ``Payload`` (or ``b""`` when there is
    none), which never compares equal to the bytes or text a mock expects.
    ``as_bytes()`` reads it without consuming it, so the body can still be sent
    if no mock matches.
    """
    if isinstance(body, bytes):
        return body
    try:
        return await body.as_bytes()
    except (TypeError, ValueError):
        # as_bytes() can still fail, e.g. on a custom Payload subclass whose
        # inherited as_bytes() decodes binary data as UTF-8, or on a closed
        # file. Reading is only for matching, so fail body matchers instead
        # of breaking the request: mocks that ignore the body still match.
        return None


def _set_cookies(response: aiohttp.ClientResponse) -> None:
    """
    Sets the response cookies from its ``Set-Cookie`` headers.

    aiohttp does this in ``ClientResponse.start()``, which reads the response
    from a connection, so it never runs for a mocked response. The session
    updates its cookie jar from the same attribute.
    """
    cookies = tuple(response.headers.getall("Set-Cookie", ()))
    if not cookies:
        return

    # aiohttp reads cookies from this attribute since 3.12.7
    if not hasattr(response, "_raw_cookie_headers"):
        warnings.warn(
            f"pook's support for aiohttp response cookies requires "
            f"aiohttp>=3.12.7, but {aiohttp.__version__} is installed: cookies "
            f"from mocked responses will not be set. Upgrade aiohttp to use them.",
            stacklevel=2,
        )
        return

    response._raw_cookie_headers = cookies


class SimpleContent(StreamReader):
    """
    A stream that already holds the whole mocked body, so that every way of
    reading from it behaves as it does for a real response.
    """

    def __init__(self, content, *, chunked=False, compression=None):
        # The stream only uses the protocol to pause and resume the connection
        protocol = mock.Mock(_reading_paused=False)
        super().__init__(protocol, limit=2**16, loop=asyncio.get_running_loop())
        chunks = content if isinstance(content, list) else [content]
        if not compression:
            self._feed(self, chunks, chunked)
            return
        try:
            self._feed(DeflateBuffer(self, compression), chunks, chunked)
        except ContentEncodingError as error:
            # Raised when the body is read, as for a real response
            self.set_exception(aiohttp.ClientPayloadError(str(error)))

    @staticmethod
    def _feed(stream, chunks, chunked):
        for chunk in chunks:
            # Mark where each chunk ends, for iter_chunks() and readchunk()
            if chunked:
                stream.begin_http_chunk_receiving()
            # Newer versions of aiohttp decompress a large body in several steps
            while stream.feed_data(chunk, len(chunk)):
                chunk = b""
            if chunked:
                stream.end_http_chunk_receiving()
        stream.feed_eof()


def HTTPResponse(session: aiohttp.ClientSession, *args, **kw):
    response_cls = session._response_class

    # aiohttp 3.14 added a required keyword-only ``stream_writer`` argument.
    # Only pass it when the installed version expects it.
    if "stream_writer" in inspect.signature(response_cls.__init__).parameters:
        kw.setdefault("stream_writer", mock.Mock(output_size=0))

    return response_cls(
        *args,
        request_info=mock.Mock(),
        writer=None,
        continue100=None,
        timer=TimerNoop(),
        traces=[],
        loop=mock.Mock(),
        # The response copies its charset resolver from the session, so this
        # must be the real session or ``text()`` fails whenever the reply
        # carries no charset.
        session=session,
        **kw,
    )
