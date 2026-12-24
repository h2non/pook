from __future__ import annotations

import functools
from inspect import iscoroutinefunction
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine

    from .engine import Engine


def activate_async(
    fn: Callable[..., Any], _engine: Engine
) -> Callable[..., Coroutine[Any, Any, Any]]:
    """
    Async version of activate decorator

    Arguments:
        fn (function): function that be wrapped by decorator.
        _engine (Engine): pook engine instance

    Returns:
        function: decorator wrapper function.
    """

    @functools.wraps(fn)
    async def wrapper(*args: Any, **kw: Any) -> Any:
        _engine.activate()
        try:
            if iscoroutinefunction(fn):
                return await fn(*args, **kw)
            else:
                fn(*args, **kw)
        finally:
            _engine.disable()
            _engine.reset()

    return wrapper
