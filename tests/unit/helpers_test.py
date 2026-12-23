import pytest

import pook
from pook.exceptions import PookInvalidArgument


@pytest.mark.parametrize("cls", (pook.Mock, pook.Request, pook.Response))
def test_unknown_keyword_argument(cls):
    with pytest.raises(PookInvalidArgument, match="Unsupported argument: nonsense"):
        cls(nonsense=1)


def test_unknown_response_keyword_argument_keeps_its_prefix():
    with pytest.raises(PookInvalidArgument, match="argument: response_nonsense"):
        pook.Mock(response_nonsense=1)
