import pytest

from pook import Engine, Request
from pook.exceptions import PookNoMatches


@pytest.fixture
def engine():
    return Engine()


def test_engine_use_network_filter(engine):
    assert len(engine.network_filters) == 0
    engine.use_network_filter(lambda x: x)
    assert len(engine.network_filters) == 1


def test_engine_enable_network(engine):
    assert len(engine.network_filters) == 0
    engine.enable_network("http://foo", "http://bar")
    assert len(engine.network_filters) == 2


def test_engine_reset_preserves_network_filters(engine):
    engine.enable_network("foo.com")
    engine.reset()

    assert engine.should_use_network(Request(url="http://foo.com"))
    assert not engine.should_use_network(Request(url="http://bar.com"))


def test_engine_add_remove_interceptor(engine):
    class Interceptor:
        def __init__(self, engine):
            self.engine = engine

        def activate(self):
            pass

        def disable(self):
            pass

    before = len(engine.mock_engine.interceptors)
    engine.add_interceptor(Interceptor)
    assert len(engine.mock_engine.interceptors) == before + 1
    assert engine.remove_interceptor("Interceptor") is True
    assert len(engine.mock_engine.interceptors) == before


def test_engine_isunmatched(engine):
    assert engine.isunmatched() is False
    engine.unmatched_reqs.append(object())
    assert engine.isunmatched() is True


def test_engine_filter(engine):
    calls = []

    def allow(request, engine_):
        calls.append((request, engine_))
        return True

    class Filters:
        def only_get(self, request, engine_):
            return request.method == "GET"

    mock = engine.mock("http://foo.com", method="*").persist()
    engine.filter(allow, Filters().only_get)

    request = Request("GET", url="http://foo.com")
    assert engine.match(request) is mock
    assert calls == [(request, engine)]

    # A rejected request is never mocked: it either fails or uses the network
    post = Request("POST", url="http://foo.com")
    with pytest.raises(PookNoMatches, match="An engine filter rejected"):
        engine.match(post)

    engine.enable_network()
    assert not engine.match(post)
    assert engine.unmatched_requests() == [post]
    assert mock.total_matches == 1


def test_engine_map(engine):
    class Tenant:
        def __init__(self, name):
            self.name = name

        def add_header(self, request, engine_):
            request.headers = {"X-Tenant": self.name}
            return request

    def to_bar(request, engine_):
        request.url = "http://bar.com"
        return request

    mock = engine.mock("http://bar.com", headers={"X-Tenant": "one"}).persist()

    with pytest.raises(PookNoMatches):
        engine.match(Request("GET", url="http://foo.com"))

    engine.map(to_bar, Tenant("one").add_header)
    assert engine.match(Request("GET", url="http://foo.com")) is mock
