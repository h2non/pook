from __future__ import annotations

import re
from typing import TYPE_CHECKING
from urllib.parse import urlparse

from ..regex import Pattern, isregex
from .base import BaseMatcher
from .path import PathMatcher
from .query import QueryMatcher

if TYPE_CHECKING:
    from ..request import Request

# URI protocol test regular expression
protoregex: re.Pattern[str] = re.compile("^http[s]?://", re.IGNORECASE)


class URLMatcher(BaseMatcher):
    """
    URLMatcher implements an URL schema matcher.
    """

    # Matches URL as regular expression
    regex: bool = False

    def __init__(self, url: str | re.Pattern[str]) -> None:
        if not url:
            raise ValueError("url argument cannot be empty")

        # Store original URL value
        self.url: str | re.Pattern[str] = url

        # Process as regex value
        if isinstance(url, Pattern) or isregex(url):
            self.regex = True
            self.expectation = url
        else:
            # Add protocol prefix in the URL
            if not protoregex.match(url):
                url = f"http://{url}"
            self.url = url
            self.expectation = urlparse(url)

    def match_path(self, req: Request) -> bool:
        path = self.expectation.path
        if not path:
            return True
        return PathMatcher(path).match(req)

    def match_query(self, req: Request) -> bool:
        query = self.expectation.query
        if not query:
            return True
        return QueryMatcher(query).match(req)

    @BaseMatcher.matcher
    def match(self, req: Request) -> bool:
        url = self.expectation

        # Match as regex
        if self.regex:
            return self.compare(url, req.url.geturl(), regex_expr=True)

        # Match URL
        return all(
            [
                self.compare(url.scheme, req.url.scheme),
                self.compare(url.hostname, req.url.hostname),
                self.compare(url.port or req.url.port, req.url.port),
                self.match_path(req),
                self.match_query(req),
            ]
        )

    def __str__(self) -> str:
        return str(self.url)

    def __repr__(self) -> str:
        return f"{self.name}({self.url})"
