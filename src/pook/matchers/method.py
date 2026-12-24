from __future__ import annotations

from typing import TYPE_CHECKING

from .base import BaseMatcher

if TYPE_CHECKING:
    from ..request import Request


class MethodMatcher(BaseMatcher):
    """
    MethodMatcher implements.
    """

    @BaseMatcher.matcher
    def match(self, req: Request) -> bool:
        return self.expectation == "*" or self.compare(
            req.method.lower(), self.expectation.lower()
        )
