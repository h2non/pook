from __future__ import annotations

from abc import ABCMeta, abstractmethod
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ..engine import Engine


class BaseInterceptor:
    """
    BaseInterceptor provides a base class for HTTP traffic
    interceptors implementations.
    """

    __metaclass__ = ABCMeta

    def __init__(self, engine: Engine) -> None:
        self.patchers: list[Any] = []
        self.engine: Engine = engine

    @property
    def name(self) -> str:
        """
        Exposes the interceptor class name.
        """
        return type(self).__name__

    @abstractmethod
    def activate(self) -> None:
        """
        Activates the traffic interceptor.
        This method must be implemented by any interceptor.
        """
        raise NotImplementedError("Sub-classes must implement `activate`")

    @abstractmethod
    def disable(self) -> None:
        """
        Disables the traffic interceptor.
        This method must be implemented by any interceptor.
        """
        raise NotImplementedError("Sub-classes must implement `disable`")
