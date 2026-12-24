from __future__ import annotations

import functools
from abc import ABCMeta, abstractmethod
from copy import deepcopy
from typing import TYPE_CHECKING, Any

from ..compare import compare

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Concatenate, ParamSpec, TypeVar

    from ..request import Request

    M = TypeVar("M", bound="BaseMatcher")
    P = ParamSpec("P")


class BaseMatcher:
    """
    BaseMatcher implements the basic HTTP request matching interface.
    """

    __metaclass__ = ABCMeta

    # Negate matching if necessary
    negate: bool = False

    def __init__(self, expectation: Any, negate: bool = False) -> None:
        if not expectation:
            raise ValueError("expectation argument cannot be empty")

        self.negate = negate
        self._expectation = expectation

    @property
    def name(self) -> str:
        return type(self).__name__

    @property
    def expectation(self) -> Any:
        return self._expectation

    @expectation.setter
    def expectation(self, value: Any) -> None:
        self._expectation = value

    @abstractmethod
    def match(self, request: Request) -> bool:
        """
        Match performs the value matching.
        This is an abstract method that must be implemented by child classes.

        Arguments:
            request (pook.Request): request object to match.
        """

    def compare(self, value: Any, expectation: Any, regex_expr: bool = False) -> bool:
        """
        Compares two values with regular expression matching support.

        Arguments:
            value (mixed): value to compare.
            expectation (mixed): value to match.
            regex_expr (bool, optional): enables string based regex matching.

        Returns:
            bool
        """
        return compare(value, expectation, regex_expr=regex_expr)

    def to_dict(self) -> dict[str, Any]:
        """
        Returns the current matcher representation as dictionary.

        Returns:
            dict
        """
        return {self.name: deepcopy(self.expectation)}

    def __repr__(self) -> str:
        return f"{self.name}({self.expectation})"

    def __str__(self) -> str:
        return str(self.expectation)

    @staticmethod
    def matcher(
        fn: Callable[Concatenate[M, P], bool],
    ) -> Callable[Concatenate[M, P], bool]:
        @functools.wraps(fn)
        def wrapper(self: M, *args: P.args, **kwargs: P.kwargs) -> bool:
            result = fn(self, *args, **kwargs)
            return not result if self.negate else result

        return wrapper


class ExistsMatcher(BaseMatcher, metaclass=ABCMeta):
    """
    Base class for matchers that only check for existence.
    """

    @property
    @abstractmethod
    def request_attr(self) -> str:
        """
        The attribute from the request in which to check for existence of the expectation.
        """
        ...

    def get_request_attribute(self, request: Request) -> Any:
        """
        Retrieve attribute from the request in which existence should be checked.
        """
        if self.request_attr is None:
            raise ValueError("`request_attr` must not be None")

        return getattr(request, self.request_attr)

    @BaseMatcher.matcher
    def match(self, request: Request) -> bool:
        attribute = self.get_request_attribute(request)
        assert (
            attribute is not None
        ), f"Expected request to have {self.request_attr} with {self.expectation}, but no {self.request_attr} found on the request"

        assert (
            self.expectation in attribute
        ), f"{self.expectation} not found in request's {self.request_attr}"

        return True
