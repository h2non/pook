from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from ..assertion import equal
from .base import BaseMatcher

if TYPE_CHECKING:
    from ..request import Request


def _select_fields(expected: Any, actual: Any) -> Any:
    """Keep only requested object fields, leaving other JSON values intact."""
    if isinstance(expected, dict) and isinstance(actual, dict):
        return {
            key: _select_fields(value, actual[key])
            for key, value in expected.items()
            if key in actual
        }
    return actual


class JSONMatcher(BaseMatcher):
    """
    Match JSON documents of equivalent value.

    JSON documents are matched on the structured data in the document,
    rather than on the strict organisation of the document.

    The following two JSON snippets are treated as identical by this matcher:

        {"a": "one", "b": ["two"]}

    ... is considered idential to ...

        {"b": ["two"], "a": "one"}

    In other words, the order does not matter in comparison.

    Use ``BodyMatcher`` to strictly match the exact textual structure.
    """

    def __init__(self, data: Any, *, subset: bool = False) -> None:
        if subset and not isinstance(data, str):
            data = json.dumps(data)
        BaseMatcher.__init__(self, data)
        self.subset: bool = subset

        if isinstance(data, str):
            self.expectation = json.loads(data)

    @BaseMatcher.matcher
    def match(self, req: Request) -> bool:
        x = json.dumps(self.expectation, sort_keys=True, indent=4)
        actual = req.json
        if self.subset:
            actual = _select_fields(self.expectation, actual)
        y = json.dumps(actual, sort_keys=True, indent=4)

        return equal(x, y)
