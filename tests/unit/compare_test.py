import re

import pytest

from pook.compare import compare


@pytest.mark.parametrize(
    ("expr", "value"),
    [
        ("!!foo", "bar"),
        ("!! foo", "bar"),
        ("!!^foo$", "foobar"),
    ],
)
def test_negated_expression_matches_other_values(expr, value):
    assert compare(expr, value, regex_expr=True)


@pytest.mark.parametrize(
    ("expr", "value"),
    [
        ("!!foo", "foo"),
        ("!! foo", "foo"),
    ],
)
def test_negated_expression_rejects_the_value_it_names(expr, value):
    with pytest.raises(AssertionError):
        compare(expr, value, regex_expr=True)


def test_plain_expression_still_matches():
    assert compare("foo", "foo")
    assert compare(re.compile("^fo+$"), "foo")
    with pytest.raises(AssertionError):
        compare("foo", "bar")
