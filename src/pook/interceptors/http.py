import io
import socket
from contextvars import ContextVar
from http.client import _CS_REQ_SENT, HTTPMessage  # ty: ignore[missing-module-member]
from http.client import HTTPSConnection

from http.client import (
    responses as http_reasons,
)
from unittest import mock

from pook.request import Request
from pook.interceptors.base import BaseInterceptor

PATCHES = ("http.client.HTTPConnection.request",)

RESPONSE_CLASS = "HTTPResponse"
RESPONSE_PATH = "http.client"

# The connection class of the pool while the urllib3 interceptor sends a real
# request. urllib3 1.x sends it through http.client, where it must not be
# intercepted a second time. Other connections made meanwhile still are, e.g. by
# a generator that produces the request body.
URLLIB3_BYPASS = ContextVar("URLLIB3_BYPASS", default=())


def HTTPResponse(*args, **kw):
    # Dynamically load package
    module = __import__(RESPONSE_PATH, fromlist=(RESPONSE_CLASS,))
    HTTPResponse = getattr(module, RESPONSE_CLASS)

    # Return response instance
    return HTTPResponse(*args, **kw)


def encode_chunks(chunks):
    """
    Encodes the body of a ``Transfer-Encoding: chunked`` response.

    Each chunk is sent after its size, and a size of 0 ends the body.
    """
    # An empty chunk would end the body early
    chunks = [chunk for chunk in chunks if chunk]
    return b"".join(b"%X\r\n%b\r\n" % (len(c), c) for c in [*chunks, b""])


class SocketMock(socket.socket):
    def __init__(self):
        pass

    def makefile(self, *args, **kw):
        pass

    def close(self, *args, **kw):
        pass


class HTTPClientInterceptor(BaseInterceptor):
    """
    urllib / http.client HTTP traffic interceptor.
    """

    def _on_request(self, _request, conn, method, url, body=None, headers=None, **kw):
        # Create request contract based on incoming params
        req = Request(method)
        req.headers = headers or {}
        req.body = body

        if isinstance(conn, HTTPSConnection):
            schema = "https"
        else:
            schema = "http"

        # Compose URL
        req.url = f"{schema}://{conn.host}:{conn.port}{url}"

        # Match the request against the registered mocks in pook
        mock = self.engine.match(req)

        # If cannot match any mock, run real HTTP request since networking,
        # otherwise this statement won't be reached
        # (an exception will be raised before).
        if not mock:
            return _request(conn, method, url, body=body, headers=headers, **kw)

        # Shortcut to mock response
        res = mock._response
        res_body = res._body or b""
        chunks = res_body if isinstance(res_body, list) else [res_body]
        res_body = b"".join(chunks)

        mockres = HTTPResponse(SocketMock(), method=method, url=url)
        mockres.version = 11
        mockres.status = res._status
        # urllib requires `code` to be set, rather than `status`
        mockres.code = res._status
        mockres.reason = http_reasons.get(res._status)
        mockres.headers = HTTPMessage()

        for hkey, hval in res._headers.iterlines():
            mockres.headers.add_header(hkey, hval)

        # Set what http.client sets when it parses the headers of a response
        transfer_encoding = mockres.headers.get("Transfer-Encoding")
        mockres.chunked = (transfer_encoding or "").lower() == "chunked"
        mockres.chunk_left = None
        if mockres.chunked:
            res_body = encode_chunks(chunks)
        if transfer_encoding:
            # The size of the body isn't known until it has been read
            mockres.length = None
        else:
            mockres.length = len(res_body)
            if "Content-Length" not in mockres.headers:
                mockres.headers["Content-Length"] = str(mockres.length)

        # Buffered like a real response, which peek() needs
        mockres.fp = io.BufferedReader(io.BytesIO(res_body))

        def getresponse():
            return mockres

        conn.getresponse = getresponse

        conn.__response = mockres
        conn.__state = _CS_REQ_SENT

        return mockres

    def _patch(self, path):
        def handler(conn, method, url, body=None, headers=None, **kw):
            # Detect if httplib was called by urllib3 interceptor
            if isinstance(conn, URLLIB3_BYPASS.get()):
                # Call original patched function
                return request(conn, method, url, body=body, headers=headers, **kw)

            # Otherwise call the request interceptor
            return self._on_request(
                request, conn, method, url, body=body, headers=headers, **kw
            )

        try:
            # Create a new patcher for Urllib3 urlopen function
            # used as entry point for all the HTTP communications
            patcher = mock.patch(path, handler)
            # Retrieve original patched function that we might need for real
            # networking
            request = patcher.get_original()[0]
            # Start patching function calls
            patcher.start()
        except Exception:
            # Exceptions may accur due to missing package
            # Ignore all the exceptions for now
            pass
        else:
            self.patchers.append(patcher)

    def activate(self):
        """
        Activates the traffic interceptor.
        This method must be implemented by any interceptor.
        """
        [self._patch(path) for path in PATCHES]

    def disable(self):
        """
        Disables the traffic interceptor.
        This method must be implemented by any interceptor.
        """
        [patch.stop() for patch in self.patchers]
