"""
Types shared by the annotations of the public API.

This module is only meant to be imported while type checking.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterable, Mapping
from typing import TYPE_CHECKING, Any, Protocol, TypeAlias, TypedDict

if TYPE_CHECKING:
    from .engine import Engine
    from .mock import Mock
    from .request import Request
    from .response import Response

StrOrRegex: TypeAlias = "str | re.Pattern[str]"
BodyExpectation: TypeAlias = "str | bytes | re.Pattern[str] | re.Pattern[bytes]"
ResponseBody: TypeAlias = "str | bytes | list[str] | list[bytes] | list[str | bytes]"
Headers: TypeAlias = "Mapping[str, Any] | Iterable[tuple[str, Any]]"
FilePath: TypeAlias = "str | os.PathLike[str]"

# Mock and TypedDict classes have a `type` member, which hides the builtin.
ExceptionType: TypeAlias = "type[BaseException]"
ExceptionOrType: TypeAlias = "BaseException | type[BaseException]"
SimulatedError: TypeAlias = "str | BaseException | type[BaseException]"

MockFilter: TypeAlias = "Callable[[Request, Mock], object]"
MockMapper: TypeAlias = "Callable[[Request, Mock], Request]"
MockCallback: TypeAlias = "Callable[[Request, Mock], object]"
EngineFilter: TypeAlias = "Callable[[Request, Engine], object]"
EngineMapper: TypeAlias = "Callable[[Request, Engine], Request]"
NetworkFilter: TypeAlias = "Callable[[Request], object]"


class Matcher(Protocol):
    """Minimum interface of a custom matcher."""

    def match(self, request: Request, /) -> object: ...


class CustomMockEngine(Protocol):
    """Minimum interface of a custom mock engine."""

    def activate(self) -> object: ...

    def disable(self) -> object: ...


class ReplyOptions(TypedDict, total=False):
    """Keyword arguments of ``Mock.reply()``."""

    body: ResponseBody
    content: str
    file: FilePath
    headers: Headers
    json: Any
    type: str
    xml: str | bytes


class ResponseOptions(ReplyOptions, total=False):
    """Keyword arguments of ``Response``."""

    mock: Mock
    status: int


class RequestOptions(TypedDict, total=False):
    """Keyword arguments of ``Request``, except for ``method``."""

    body: BodyExpectation | None
    extra: dict[Any, Any]
    headers: Headers
    json: Any
    query: str
    url: StrOrRegex
    xml: BodyExpectation


class _MockOptions(TypedDict, total=False):
    add_matcher: Matcher
    body: BodyExpectation
    callback: MockCallback
    content: StrOrRegex
    delay: int
    error: SimulatedError
    file: FilePath
    filter: MockFilter
    header_present: str
    headers: dict[str, Any]
    headers_present: list[str] | tuple[str, ...]
    json: Any
    jsonschema: str | dict[str, Any]
    map: MockMapper
    param_exists: str
    params: str | dict[str, Any]
    path: StrOrRegex
    persist: bool
    reply: int
    status: int
    times: int
    type: StrOrRegex
    use: Matcher
    xml: BodyExpectation

    reply_body: ResponseBody
    reply_content: str
    reply_file: FilePath
    reply_headers: Headers
    reply_json: Any
    reply_status: int
    reply_type: str
    reply_xml: str | bytes

    response_body: ResponseBody
    response_content: str
    response_file: FilePath
    response_headers: Headers
    response_json: Any
    response_status: int
    response_type: str
    response_xml: str | bytes


class MockOptions(_MockOptions, total=False):
    """Keyword arguments of ``Mock``."""

    method: StrOrRegex
    url: StrOrRegex


class MethodMockOptions(_MockOptions, total=False):
    """Keyword arguments of ``pook.get()``, ``pook.post()`` and similar."""

    activate: bool
    request: Request
    response: Response


class EngineMockOptions(MethodMockOptions, total=False):
    """Keyword arguments of ``pook.mock()``."""

    method: StrOrRegex
