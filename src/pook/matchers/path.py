from __future__ import annotations

from typing import TYPE_CHECKING

from .base import BaseMatcher

if TYPE_CHECKING:
    from ..request import Request


class PathMatcher(BaseMatcher):
    """
    PathMatcher implements an URL path matcher.
    """

    @BaseMatcher.matcher
    def match(self, req: Request) -> bool:
        return self.compare(self.expectation, req.url.path)
