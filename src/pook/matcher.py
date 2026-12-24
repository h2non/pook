from __future__ import annotations

from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from ._types import Matcher
    from .request import Request


class MatcherEngine(List["Matcher"]):
    """
    HTTP request matcher engine used by `pook.Mock` to test if an
    intercepted outgoing HTTP request must be mocked out or not.
    """

    def add(self, matcher: Matcher) -> None:
        """
        Adds a new matcher function to the current engine.

        Arguments:
            matcher (function): matcher function to be added.
        """
        self.append(matcher)

    def flush(self) -> None:
        """
        Flushes the current matcher engine, removing all the registered
        matcher functions.
        """
        self.clear()

    def match(self, request: Request) -> tuple[bool, list[str]]:
        """
        Match the given HTTP request instance against the registered
        matcher functions in the current engine.

        Arguments:
            request (pook.Request): outgoing request to match.

        Returns:
            tuple(bool, list[str]): ``True`` if all matcher tests
                passes, otherwise ``False``. Also returns an optional list
                of error exceptions.
        """
        errors: list[str] = []

        def match(matcher: Matcher) -> object:
            try:
                return matcher.match(request)
            except Exception as err:
                errors.append(f"{type(matcher).__name__}: {err}")
                return False

        return all([match(matcher) for matcher in self]), errors

    def __repr__(self) -> str:
        """
        Returns an human friendly readable instance data representation.

        Returns:
            str
        """
        matchers = [repr(matcher) for matcher in self]
        return "MatcherEngine([\n  {}\n])".format(",\n  ".join(matchers))
