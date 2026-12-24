from __future__ import annotations

import json as _json
from typing import TYPE_CHECKING, Any
from urllib.parse import ParseResult, parse_qs, urlparse, urlunparse

from .headers import HTTPHeaderDict
from .helpers import trigger_methods
from .matchers.url import protoregex
from .regex import Pattern, isregex

if TYPE_CHECKING:
    from typing_extensions import Self, Unpack

    from ._types import BodyExpectation, Headers, RequestOptions, StrOrRegex


class Request:
    """
    Request object representing the request mock expectation DSL.

    Arguments:
        method (str): HTTP method to match. Defaults to ``GET``.
        url (str): URL request to intercept and match.
        headers (dict): HTTP headers to match.
        query (dict): URL query params to match. Complementely to URL
            defined query params.
        body (bytes|regex): request body payload to match.
        json (str|dict|list): JSON payload body structure to match.
        xml (str): XML payload data structure to match.
    """

    # Store keys
    keys: tuple[str, ...] = ("method", "headers", "body", "url", "query", "xml", "json")
    """
    :meta private:
    """

    def __init__(
        self, method: StrOrRegex = "GET", **kw: Unpack[RequestOptions]
    ) -> None:
        self._url: ParseResult | StrOrRegex | None = None
        self._body: Any = None
        self._query: dict[str, list[str]] | None = None
        self._method = method
        self._extra = kw.get("extra")
        self._headers = HTTPHeaderDict()

        trigger_methods(self, kw, self.keys)

    @property
    def method(self) -> str | Any:
        """HTTP method to match. Defaults to ``GET``."""
        return self._method

    @method.setter
    def method(self, method: StrOrRegex) -> None:
        self._method = method

    @property
    def headers(self) -> HTTPHeaderDict:
        """HTTP headers to match."""
        return self._headers

    @headers.setter
    def headers(self, headers: Headers) -> None:
        self._headers.extend(headers)

    @property
    def extra(self) -> dict[Any, Any] | None:
        return self._extra

    @extra.setter
    def extra(self, extra: dict[Any, Any]) -> None:
        if not isinstance(extra, dict):
            raise TypeError("extra must be a dictionary")
        self._extra = extra

    @property
    def url(self) -> ParseResult | Any:
        """URL request to intercept and match."""
        return self._url

    @url.setter
    def url(self, url: StrOrRegex) -> None:
        if isinstance(url, Pattern) or isregex(url):
            self._url = url
        else:
            if not protoregex.match(url):
                url = f"http://{url}"
            self._url = urlparse(url)
            # keep_blank_values necessary for `param_exists` when a parameter has no value but is present
            self._query = (
                parse_qs(self._url.query, keep_blank_values=True)
                if self._url.query
                else self._query
            )

    @property
    def rawurl(self) -> str | Any:
        if isregex(self._url):
            return self._url
        return urlunparse(self._url)  # ty: ignore[no-matching-overload]

    @property
    def query(self) -> dict[str, list[str]] | None:
        """URL query params to match. Complementary to URL defined query params."""
        return self._query

    @query.setter
    def query(self, params: str) -> None:
        self._query = parse_qs(params)

    @property
    def body(self) -> bytes | Any:
        """request body payload to match."""
        return self._body

    @body.setter
    def body(self, body: Any) -> None:
        if hasattr(body, "encode"):
            body = body.encode("utf-8", "backslashreplace")

        self._body = body

    @property
    def json(self) -> Any:
        """JSON payload body structure to match."""
        return _json.loads(self.body.decode("utf-8"))

    @json.setter
    def json(self, data: Any) -> None:
        if isinstance(data, str):
            self.body = data
        else:
            self.body = _json.dumps(data)

    @property
    def xml(self) -> str:
        """XML payload data structure to match."""
        return self.body.decode("utf-8")

    @xml.setter
    def xml(self, data: BodyExpectation) -> None:
        self.body = data

    def copy(self) -> Self:
        """
        Copies the current Request object instance for side-effects purposes.

        Returns:
            pook.Request: copy of the current Request instance.
        """
        req = type(self)()
        req.__dict__ = self.__dict__.copy()
        req._headers = self.headers.copy()
        return req

    def __repr__(self) -> str:
        """
        Returns an human friendly readable instance data representation.

        Returns:
            str
        """
        entries = []

        entries.append(f"Method: {self._method}")
        entries.append(f"URL: {self._url if isregex(self._url) else self.rawurl}")

        if self._query:
            entries.append(f"Query: {self._query}")

        if self._headers:
            entries.append(f"Headers: {self._headers}")

        if self._body:
            entries.append(f"Body: {self._body}")

        separator = "=" * 50
        return (separator + "\n{}\n" + separator).format("\n".join(entries))
