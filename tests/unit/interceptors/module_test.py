from types import SimpleNamespace

import pytest
from multidict import CIMultiDict

from pook import interceptors


class CustomInterceptor(interceptors.BaseInterceptor):
    def activate(self): ...

    def disable(self): ...


def test_add_custom_interceptor():
    interceptors.add(CustomInterceptor)

    assert CustomInterceptor in interceptors.interceptors


def test_aiohttp_interceptor_loads_on_supported_aiohttp(recwarn):
    from pook.interceptors.aiohttp import AIOHTTPInterceptor

    assert interceptors._load_aiohttp_interceptor() is AIOHTTPInterceptor
    assert not recwarn.list


def test_aiohttp_older_than_3_12_1_warns_instead_of_failing(monkeypatch):
    # Payload.as_bytes() is what marks aiohttp 3.12.1; remove it to simulate
    # an older release.
    from aiohttp.payload import Payload

    monkeypatch.delattr(Payload, "as_bytes")

    with pytest.warns(UserWarning, match=r"requires aiohttp>=3\.12\.1"):
        assert interceptors._load_aiohttp_interceptor() is None


def test_aiohttp_older_than_3_12_7_warns_about_response_cookies():
    from pook.interceptors.aiohttp import _set_cookies

    # ClientResponse._raw_cookie_headers is what marks aiohttp 3.12.7; leave it
    # out to simulate an older release.
    response = SimpleNamespace(headers=CIMultiDict({"Set-Cookie": "a=1"}))

    with pytest.warns(UserWarning, match=r"requires aiohttp>=3\.12\.7"):
        _set_cookies(response)  # ty: ignore[invalid-argument-type]
