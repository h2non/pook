from __future__ import annotations

from collections.abc import Generator
from types import ModuleType

import pytest

import pook as pook_mod


@pytest.fixture
def pook() -> Generator[ModuleType, None, None]:
    """Pytest fixture for HTTP traffic mocking and testing"""
    with pook_mod.use():
        yield pook_mod
