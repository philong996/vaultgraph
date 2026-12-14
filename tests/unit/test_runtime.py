"""The Runtime's embedder: loaded on the first search, dropped after a quiet spell."""

from __future__ import annotations

import time

import pytest

from tests.fakes import FakeBackend
from vaultgraph.features import search
from vaultgraph.embedding.embedder import Embedder
from vaultgraph.runtime import Runtime


class ClosableBackend(FakeBackend):
    def __init__(self) -> None:
        super().__init__()
        self.closed = False

    def close(self) -> None:
        self.closed = True


@pytest.fixture(autouse=True)
def no_neo4j(monkeypatch):
    """search_chunks only embeds the query: no Neo4j."""
    monkeypatch.setattr(search, "search_chunks", lambda client, embedder, query, limit, **kind: embedder.embed_query(query) and [])


def runtime(settings, minutes: float):
    backends: list[ClosableBackend] = []

    def factory(_settings):
        backends.append(ClosableBackend())
        return Embedder(backends[-1], dimensions=32, query_instruction="")

    s = settings.model_copy(update={"embedding": settings.embedding.model_copy(update={"unload_idle_minutes": minutes})})
    return Runtime(settings=s, client=None, embedder_factory=factory), backends  # type: ignore[arg-type]


def wait_until(condition, timeout: float = 2.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.01)
    return condition()


def test_the_model_is_dropped_after_the_idle_time(settings):
    rt, backends = runtime(settings, minutes=0.1 / 60)  # 0.1 s
    rt.search_chunks("q", 5)
    assert rt.embedder_loaded and not backends[0].closed

    assert wait_until(lambda: backends[0].closed)
    assert rt.embedder_loaded is False and rt._embedder is None


def test_a_search_in_the_idle_time_keeps_the_model(settings):
    rt, backends = runtime(settings, minutes=0.3 / 60)  # 0.3 s
    rt.search_chunks("q", 5)
    time.sleep(0.2)
    rt.search_chunks("q", 5)  # restarts the quiet spell
    time.sleep(0.2)  # 0.4 s after the first search, 0.2 s after the second
    assert not backends[0].closed and rt.embedder_loaded

    assert wait_until(lambda: backends[0].closed)
    assert len(backends) == 1  # one model the whole time


def test_the_next_search_loads_the_model_again(settings):
    rt, backends = runtime(settings, minutes=0.05 / 60)
    rt.search_chunks("q", 5)
    assert wait_until(lambda: backends[0].closed)

    rt.search_chunks("q", 5)
    assert len(backends) == 2 and rt.embedder_loaded and not backends[1].closed
    rt.close()


def test_zero_keeps_the_model_loaded(settings):
    rt, backends = runtime(settings, minutes=0)
    rt.search_chunks("q", 5)
    assert rt._unload_timer is None
    time.sleep(0.05)
    assert rt.embedder_loaded and not backends[0].closed


def test_close_stops_the_check_and_frees_the_model(settings):
    rt, backends = runtime(settings, minutes=10)
    rt.search_chunks("q", 5)
    assert rt._unload_timer is not None and rt._unload_timer.is_alive()

    rt.close()
    assert backends[0].closed and rt._unload_timer is None and rt.embedder_loaded is False


def test_close_before_any_search_does_nothing(settings):
    rt, backends = runtime(settings, minutes=10)
    rt.close()
    assert backends == []


def test_embedder_close_calls_the_backend_close_when_it_has_one():
    closable = ClosableBackend()
    Embedder(closable, dimensions=32, query_instruction="").close()
    assert closable.closed
    Embedder(FakeBackend(), dimensions=32, query_instruction="").close()  # no close(): nothing to do
