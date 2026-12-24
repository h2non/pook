from __future__ import annotations

from typing import Any

from .base import BaseMatcher
from .body import BodyMatcher
from .headers import HeaderExistsMatcher, HeadersMatcher
from .json import JSONMatcher
from .json_schema import JSONSchemaMatcher
from .method import MethodMatcher
from .path import PathMatcher
from .query import QueryMatcher, QueryParameterExistsMatcher
from .url import URLMatcher
from .xml import XMLMatcher

# Explicit symbols to export
__all__ = (
    "init",
    "add",
    "get",
    "matchers",
    "BaseMatcher",
    "MethodMatcher",
    "URLMatcher",
    "HeadersMatcher",
    "QueryMatcher",
    "PathMatcher",
    "BodyMatcher",
    "XMLMatcher",
    "JSONMatcher",
    "JSONSchemaMatcher",
    "QueryMatcher",
)

# List of built-in matchers
# This is intended to be mutable.
matchers: list[type[BaseMatcher]] = [
    MethodMatcher,
    URLMatcher,
    HeadersMatcher,
    HeaderExistsMatcher,
    QueryMatcher,
    PathMatcher,
    BodyMatcher,
    XMLMatcher,
    JSONMatcher,
    JSONSchemaMatcher,
    QueryMatcher,
    QueryParameterExistsMatcher,
]


def add(*matcher: type[BaseMatcher]) -> None:
    """
    Registers one or multiple matchers to be used by default from
    mocking engine.

    Arguments:
        *matcher (list[pook.BaseMatcher]): variadic matchers to add.
    """
    [matchers.append(m) for m in matcher]


def get(name: str) -> type[BaseMatcher] | None:
    """
    Returns a matcher class by class or alias name.

    Arguments:
        name (str): matcher class name or alias.

    Returns:
        matcher: found matcher class, otherwise ``None``.
    """
    for matcher in matchers:
        if matcher.__name__ == name or getattr(matcher, "name", None) == name:
            return matcher
    return None


def init(name: str, *args: Any, **kwargs: Any) -> BaseMatcher:
    """
    Initializes a matcher instance passing variadic arguments to
    its constructor. Acts as a delegator proxy.

    Arguments:
        name (str): matcher class name or alias to execute.
        *args (mixed): variadic argument
        **kwargs (dict): key word arguments

    Returns:
        matcher: matcher instance.

    Raises:
        ValueError: if matcher was not found.
    """
    matcher = get(name)
    if not matcher:
        raise ValueError(f"Cannot find matcher: {name}")
    return matcher(*args, **kwargs)
