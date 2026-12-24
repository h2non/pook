from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from jsonschema import validate

from .base import BaseMatcher

if TYPE_CHECKING:
    from ..request import Request


class JSONSchemaMatcher(BaseMatcher):
    """
    JSONSchema matcher validates a request body against a given JSONSchema
    definition schema.
    """

    def __init__(self, schema: str | dict[str, Any]) -> None:
        BaseMatcher.__init__(self, schema)

        if isinstance(schema, str):
            self.expectation = json.loads(schema)

    @BaseMatcher.matcher
    def match(self, req: Request) -> bool:
        req_json = req.json

        if not req_json:
            return False

        try:
            validate(req_json, self.expectation)
        except Exception:
            return False

        return True
