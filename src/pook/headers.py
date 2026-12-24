from __future__ import annotations

from collections.abc import Iterator, Mapping, MutableMapping
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from typing_extensions import Self

    from ._types import Headers


class HTTPHeaderDict(MutableMapping[str, str]):
    """
    :param headers:
        An iterable of field-value pairs. Must not contain multiple field names
        when compared case-insensitively.
    :param kwargs:
        Additional field-value pairs to pass in to ``dict.update``.

    A ``dict`` like container for storing HTTP Headers.
    Field names are stored and compared case-insensitively in compliance with
    RFC 7230. Iteration provides the first case-sensitive key seen for each
    case-insensitive pair.
    Using ``__setitem__`` syntax overwrites fields that compare equal
    case-insensitively in order to maintain ``dict``'s api. For fields that
    compare equal, instead create a new ``HTTPHeaderDict`` and use ``.add``
    in a loop.
    If multiple fields that are equal case-insensitively are passed to the
    constructor or ``.update``, the behavior is undefined and some will be
    lost.

    Usage::

        headers = HTTPHeaderDict()
        headers.add('Set-Cookie', 'foo=bar')
        headers.add('set-cookie', 'baz=quxx')
        headers['content-length'] = '7'
        headers['SET-cookie']
        > 'foo=bar, baz=quxx'
        headers['Content-Length']
        > '7'
    """

    def __init__(self, headers: Headers | None = None, **kwargs: Any) -> None:
        super(HTTPHeaderDict, self).__init__()
        # Each value is the original name followed by one or more field values
        self._container: dict[str, Any] = {}
        if headers is not None:
            if isinstance(headers, HTTPHeaderDict):
                self._copy_from(headers)
            else:
                self.extend(headers)
        if kwargs:
            self.extend(kwargs)

    def __setitem__(self, key: str, val: Any) -> None:
        self._container[key.lower()] = (key, val)

    def __getitem__(self, key: str) -> str:
        val = self._container[key.lower()]
        return ", ".join([to_string_value(v) for v in val[1:]])

    def __delitem__(self, key: str) -> None:
        del self._container[key.lower()]

    def __contains__(self, key: Any) -> bool:
        return key.lower() in self._container

    def __eq__(self, other: Any) -> bool:
        if not isinstance(other, Mapping) and not hasattr(other, "keys"):
            return False
        if not isinstance(other, type(self)):
            other = type(self)(other)
        return dict((k.lower(), v) for k, v in self.itermerged()) == dict(
            (k.lower(), v) for k, v in other.itermerged()
        )

    def __ne__(self, other: Any) -> bool:
        return not self.__eq__(other)

    __marker: Any = object()

    def __len__(self) -> int:
        return len(self._container)

    def __iter__(self) -> Iterator[str]:
        # Only provide the originally cased names
        for vals in self._container.values():
            yield vals[0]

    def pop(self, key: str, default: Any = __marker) -> Any:
        """
        D.pop(k[,d]) -> v, remove specified key and return the
        corresponding value.
        If key is not found, d is returned if given, otherwise KeyError
        is raised.
        """
        # Using the MutableMapping function directly fails due to the
        # private marker. Using ordinary dict.pop would expose the
        # internal structures. So let's reinvent the wheel.
        try:
            value = self[key]
        except KeyError:
            if default is self.__marker:
                raise
            return default
        else:
            del self[key]
            return value

    def discard(self, key: str) -> None:
        try:
            del self[key]
        except KeyError:
            pass

    def add(self, key: str, val: Any) -> None:
        """
        Adds a (name, value) pair, doesn't overwrite the value if it already
        exists.

        Usage::

            headers = HTTPHeaderDict(foo='bar')
            headers.add('Foo', 'baz')
            headers['foo']
            > 'bar, baz'
        """
        key_lower = key.lower()
        new_vals = key, val
        # Keep the common case aka no item present as fast as possible
        vals = self._container.setdefault(key_lower, new_vals)
        if new_vals is not vals:
            # new_vals was not inserted, as there was a previous one
            if isinstance(vals, list):
                # If already several items got inserted, we have a list
                vals.append(val)
            else:
                # vals should be a tuple then, i.e. only one item so far
                # Need to convert the tuple to list for further extension
                self._container[key_lower] = [vals[0], vals[1], val]

    def set(self, key: str, val: Any) -> None:
        """
        Sets a header field with the given value, removing
        previous values.

        Usage::

            headers = HTTPHeaderDict(foo='bar')
            headers.set('Foo', 'baz')
            headers['foo']
            > 'baz'
        """
        key_lower = key.lower()
        new_vals = key, val
        # Keep the common case aka no item present as fast as possible
        vals = self._container.setdefault(key_lower, new_vals)
        if new_vals is not vals:
            self._container[key_lower] = [vals[0], vals[1], val]

    def extend(self, mapping: Headers, **kwargs: Any) -> None:
        """
        Generic import function for any type of header-like object.
        Adapted version of MutableMapping.update in order to insert items
        with self.add instead of self.__setitem__
        """
        source: Any = mapping
        if isinstance(source, HTTPHeaderDict):
            for key, val in source.iteritems():
                self.add(key, val)
        elif isinstance(source, Mapping):
            for key in source:
                self.add(key, source[key])
        elif hasattr(source, "keys"):
            for key in source.keys():
                self.add(key, source[key])
        else:
            for key, value in source:
                self.add(key, value)

        for key, value in kwargs.items():
            self.add(key, value)

    def getlist(self, key: str) -> list[Any]:
        """
        Returns a list of all the values for the named field.
        Returns an empty list if the key doesn't exist.
        """
        try:
            vals = self._container[key.lower()]
        except KeyError:
            return []
        else:
            if isinstance(vals, tuple):
                return [vals[1]]
            else:
                return vals[1:]

    # Backwards compatibility for httplib
    getheaders = getlist
    getallmatchingheaders = getlist
    iget = getlist

    def __repr__(self) -> str:
        return "%s(%s)" % (type(self).__name__, dict(self.itermerged()))

    def _copy_from(self, other: HTTPHeaderDict) -> None:
        for key in other:
            val = other.getlist(key)
            if isinstance(val, list):
                # Don't need to convert tuples
                val = list(val)
            self._container[key.lower()] = [key] + val

    def copy(self) -> Self:
        clone = type(self)()
        clone._copy_from(self)
        return clone

    def iteritems(self) -> Iterator[tuple[str, Any]]:
        """
        Iterate over all header lines, including duplicate ones.
        """
        for key in self:
            vals = self._container[key.lower()]
            for val in vals[1:]:
                yield vals[0], val

    def itermerged(self) -> Iterator[tuple[str, str]]:
        """
        Iterate over all headers, merging duplicate ones together.
        """
        for key in self:
            val = self._container[key.lower()]
            yield val[0], ", ".join([to_string_value(v) for v in val[1:]])

    def iterlines(self) -> Iterator[tuple[str, str]]:
        """
        Iterate over the header lines of a response. Duplicate headers are merged,
        except for ``Set-Cookie``, which can't be: cookies can contain commas.
        See https://www.rfc-editor.org/rfc/rfc9110.html#section-5.3
        """
        for key, merged in self.itermerged():
            if key.lower() == "set-cookie":
                for val in self.getlist(key):
                    yield key, to_string_value(val)
            else:
                yield key, merged

    def items(  # ty: ignore[incompatible-method-override]
        self,
    ) -> list[tuple[str, Any]]:
        return list(self.iteritems())

    def to_dict(self) -> dict[str, Any]:
        return {key: values for key, values in self.items()}


def to_string_value(value: Any) -> str:
    """
    Retrieve a string value for an arbitrary value.

    HTTP header values are specified as ASCII strings. However,
    the specificiation also states that non-ASCII bytes should be
    treated as arbitrary data. In that case, we just rely on unicode
    escaping to return a value that at least somewhat resembles the
    inputs (at least moreso than other encodings that would significantly
    obscure the input, like base 64).

    Arguments::
        value (mixed):
            The value to cast to ``str``.

    Returns::
        str:
            Unicode escaped ``value`` if it was ``bytes``; otherwise,
            ``value`` is returned, cast through ``str``.
    """
    if hasattr(value, "decode"):
        return value.decode("unicode_escape")

    return str(value)
