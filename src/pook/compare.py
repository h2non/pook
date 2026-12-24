from __future__ import annotations

import re
from typing import Any

from .assertion import test

# Negate is used a reserved token identifier to negate matching
NEGATE = "!!"


def compile(expr: str) -> re.Pattern[str] | None:
    try:
        return re.compile(expr, re.IGNORECASE)
    except Exception:
        return None


def match(expr: str, value: str) -> bool:
    regex = compile(expr)
    if not regex:
        return False
    return regex.match(value) is not None


def strip_negate(value: str) -> str:
    return value[len(NEGATE) :].lstrip()


def compare(expr: Any, value: Any, regex_expr: bool = False) -> bool:
    """
    Compares an string or regular expression againast a given value.

    Arguments:
        expr (str|regex): string or regular expression value to compare.
        value (str): value to compare against to.
        regex_expr (bool, optional): enables string based regex matching.

    Raises:
        AssertionError: in case of assertion error.

    Returns:
        bool
    """
    # Strict equality comparison
    if expr == value:
        return True

    # Infer negate expression to match, if needed
    negate = False
    if isinstance(expr, str):
        negate = expr.startswith(NEGATE)
        expr = strip_negate(expr) if negate else expr

    try:
        # RegExp or strict equality comparison
        test(expr, value, regex_expr=regex_expr)
    except Exception as err:
        if negate:
            return True
        else:
            raise err

    if negate:
        raise AssertionError(
            f"{value!r} matches the negated expression {NEGATE + expr!r}"
        )

    return True
