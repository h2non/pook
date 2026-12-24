from __future__ import annotations

from typing import TYPE_CHECKING

from .base import BaseMatcher

if TYPE_CHECKING:
    from ..request import Request


class BodyMatcher(BaseMatcher):
    """
    BodyMatchers matches the request body via strict value comparison or
    regular expression based matching.
    """

    @BaseMatcher.matcher
    def match(self, req: Request) -> bool:
        return self.compare(self.expectation, req.body)
