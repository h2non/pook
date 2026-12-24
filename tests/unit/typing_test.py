"""
Checks the types that projects using pook see.

``hatch run typing:check`` type checks this file against the built package. It
also runs as a regular test, so that the types can't promise what pook doesn't do.
"""

# pyright: strict, reportUnnecessaryTypeIgnoreComment=true

from __future__ import annotations

import asyncio
import re
from typing import TYPE_CHECKING, Any
from urllib.request import urlopen

import pook
from pook.matchers import BaseMatcher

if TYPE_CHECKING:
    from typing_extensions import assert_type
else:

    def assert_type(value, _):
        return value


URL = "http://pook.test/users"


class HostMatcher(BaseMatcher):
    def match(self, request: pook.Request) -> bool:
        return self.compare(self.expectation, request.url.hostname)


class DuckTypedMatcher:
    def match(self, request: pook.Request) -> bool:
        return request.method == "GET"


def is_get(request: pook.Request, mock: pook.Mock) -> bool:
    return request.method == "GET"


def same_request(request: pook.Request, mock: pook.Mock) -> pook.Request:
    return request


@pook.activate
def test_chainable_api() -> None:
    urls: list[str] = []

    def on_match(request: pook.Request, mock: pook.Mock) -> None:
        urls.append(request.url.path)

    mock = (
        pook.get(URL)
        .param("page", 1)
        .params({"sort": "name"})
        .header_present("Host")
        .use(HostMatcher("pook.test"), DuckTypedMatcher())
        .filter(is_get)
        .map(same_request)
        .callback(on_match)
        .times(2)
    )
    assert_type(mock, pook.Mock)

    response = mock.reply(200).type("json").header("Server", "pook").json({"id": 1})
    assert_type(response, pook.Response)

    with urlopen(f"{URL}?page=1&sort=name") as res:
        assert res.status == 200

    assert_type(mock.calls, int)
    assert_type(mock.matched, bool)
    assert_type(mock.matches, "list[pook.Request]")
    assert mock.calls == 1
    assert urls == ["/users"]
    assert mock.matches[0].headers["host"] == "pook.test"
    assert mock.matches[0].query == {"page": ["1"], "sort": ["name"]}
    assert response.mock.calls == 1

    assert_type(pook.pending_mocks(), "list[pook.Mock]")
    assert_type(pook.unmatched_requests(), "list[pook.Request]")
    assert_type(pook.isdone(), bool)
    assert not pook.isdone()


@pook.activate
def test_keyword_arguments() -> None:
    mock = pook.post(
        re.compile(r"pook\.test/users"),
        json={"name": "James"},
        headers={"Content-Type": pook.regex("json")},
        times=1,
        reply=201,
        response_headers={"Server": "pook"},
        response_json={"id": 1},
    )
    assert_type(mock, pook.Mock)
    assert_type(pook.mock(URL, method="PUT", persist=True), pook.Mock)
    assert_type(pook.Mock(url=URL, method="GET"), pook.Mock)
    assert_type(pook.Response(status=204, body=b""), pook.Response)
    assert_type(pook.Request("GET", url=URL), pook.Request)

    options: dict[str, Any] = {"reply": 204}
    assert_type(pook.delete(URL, **options), pook.Mock)


def test_context_managers() -> None:
    with pook.use() as engine:
        assert_type(engine, pook.Engine)
        assert_type(engine.mocks, "list[pook.Mock]")

        with pook.get(URL, reply=204) as mock:
            assert_type(mock, pook.Mock)
            urlopen(URL).close()
            assert mock.calls == 1


@pook.get(URL, reply=204)
def mocked(path: str) -> int:
    with urlopen(URL + path) as res:
        status: int = res.status
    return status


@pook.on
async def activated_async(value: str) -> str:
    return value


@pook.on
def activated(value: str) -> None:
    assert pook.isactive()


def test_decorators_keep_the_signature() -> None:
    status = mocked("")
    assert_type(status, int)
    assert status == 204

    value = asyncio.run(activated_async("a"))
    assert_type(value, str)
    assert value == "a"

    activated("a")
    assert_type(pook.activate(), None)
    pook.off()


def mistakes() -> None:
    """
    Never called. Each comment is needed, or the type checkers report it as unused.
    """
    pook.get(URL, rely=200)  # type: ignore[call-arg]
    pook.get(URL).times("2")  # type: ignore[arg-type]  # ty: ignore[invalid-argument-type]
    activated(1)  # type: ignore[arg-type]  # ty: ignore[invalid-argument-type]
