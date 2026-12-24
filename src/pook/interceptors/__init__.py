from __future__ import annotations

import warnings
from typing import TYPE_CHECKING

from .base import BaseInterceptor
from .http import HTTPClientInterceptor
from .urllib3 import Urllib3Interceptor

if TYPE_CHECKING:
    from .aiohttp import AIOHTTPInterceptor as _AIOHTTPInterceptor

# Explicit symbols to export
__all__ = (
    "interceptors",
    "add",
    "get",
    "BaseInterceptor",
    "Urllib3Interceptor",
    "HTTPClientInterceptor",
    "HttpxInterceptor",
    "Httpx2Interceptor",
    "AIOHTTPInterceptor",
)

# Store built-in interceptors in pook.
interceptors: list[type[BaseInterceptor]] = [Urllib3Interceptor, HTTPClientInterceptor]


def _load_aiohttp_interceptor() -> type[_AIOHTTPInterceptor] | None:
    """
    Returns the aiohttp interceptor, or ``None`` if aiohttp is missing or too
    old. Older aiohttp warns instead of raising, so pook still works for every
    other client.
    """
    try:
        import aiohttp
        from aiohttp.payload import Payload
    except ImportError:
        return None

    # Payload.as_bytes() arrived in aiohttp 3.12.1, after client middlewares
    # (3.12.0), so it marks the oldest release the interceptor supports.
    if not hasattr(Payload, "as_bytes"):
        warnings.warn(
            f"pook's aiohttp support requires aiohttp>=3.12.1, but "
            f"{aiohttp.__version__} is installed: aiohttp requests will not "
            f"be intercepted. Upgrade aiohttp to mock them.",
            stacklevel=2,
        )
        return None

    from .aiohttp import AIOHTTPInterceptor

    return AIOHTTPInterceptor


_aiohttp_interceptor = _load_aiohttp_interceptor()
if _aiohttp_interceptor is not None:
    AIOHTTPInterceptor = _aiohttp_interceptor
    interceptors.append(AIOHTTPInterceptor)

try:
    import httpx  # noqa
    from ._httpx import HttpxInterceptor

    interceptors.append(HttpxInterceptor)
except ImportError:
    pass

try:
    import httpx2  # noqa
    from ._httpx2 import Httpx2Interceptor

    interceptors.append(Httpx2Interceptor)
except ImportError:
    pass


def add(*custom_interceptors: type[BaseInterceptor]) -> None:
    """
    Registers a new HTTP client interceptor.

    Arguments:
        *custom_interceptors (interceptor): interceptor(s) to be added.
    """
    interceptors.append(*custom_interceptors)


def get(name: str) -> type[BaseInterceptor] | None:
    """
    Returns an interceptor by class name.

    Arguments:
        name (str): interceptor class name or alias.

    Returns:
        interceptor: found interceptor class, otherwise ``None``.
    """
    for interceptor in interceptors:
        if interceptor.__name__ == name:
            return interceptor
    return None
