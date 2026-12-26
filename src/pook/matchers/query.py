from urllib.parse import parse_qs

from ..assertion import equal
from .base import BaseMatcher, ExistsMatcher


def _to_query_value(value):
    # Query string values are always strings; coerce numeric expectations
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return value


class QueryMatcher(BaseMatcher):
    """
    QueryMatcher implements an URL query params matcher.
    """

    def match_query(self, query, req_query):
        def test(key, param):
            match = req_query.get(key)
            if match is None:
                return False

            if isinstance(param, list):
                equal(len(param), len(match))
                for value, expect in zip(param, match):
                    self.compare(_to_query_value(value), expect)
            else:
                for expect in match:
                    self.compare(_to_query_value(param), expect)

            return True

        return all([test(key, query[key]) for key in query])

    @BaseMatcher.matcher
    def match(self, req):
        query = self.expectation

        # Parse and assert type
        if isinstance(query, str):
            query = parse_qs(self.expectation, keep_blank_values=True)

        # Validate query params
        if not isinstance(query, dict):
            raise ValueError("query params must be a str or dict")

        # Parse request URL query
        req_query = parse_qs(req.url.query, keep_blank_values=True)

        # Match query params
        return self.match_query(query, req_query)


class QueryParameterExistsMatcher(ExistsMatcher):
    request_attr = "query"

    def __init__(self, expectation, allow_empty, negate=False):
        super().__init__(expectation, negate)
        self.allow_empty = allow_empty

    def match(self, request):
        if not super().match(request):
            return False

        if not self.allow_empty:
            attribute = self.get_request_attribute(request)
            assert not self.is_empty(
                attribute[self.expectation]
            ), f"The request's {self.expectation} query parameter was unexpectedly empty."

        return True

    def is_empty(self, value):
        """
        Check for empty query parameter values.

        `urllib.parse.parse_qs` returns a value of `['']` for parameters that are present but without value.
        """
        return not value or value == [""]


class QueryParameterAbsentMatcher(BaseMatcher):
    @BaseMatcher.matcher
    def match(self, request):
        query = parse_qs(request.url.query, keep_blank_values=True)
        assert (
            self.expectation not in query
        ), f"The request's {self.expectation} query parameter was unexpectedly present."
        return True
