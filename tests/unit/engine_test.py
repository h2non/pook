import pytest

from pook import Engine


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
