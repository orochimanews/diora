from __future__ import annotations

import pytest

from diora.adapters.storage.cache import TtlCache
from diora.adapters.storage.json_store import JsonStore
from diora.core.errors import MediaSourceError
from diora.domain.models import Track
from diora.services.search_service import SearchService
from tests.conftest import Recorder


class FakeProvider:
    def __init__(self) -> None:
        self.calls: list[tuple[str, int]] = []
        self.fail = False

    def search(self, query: str, limit: int) -> list[Track]:
        self.calls.append((query, limit))
        if self.fail:
            raise MediaSourceError("quota dépassé")
        return [Track(id=f"{query}-{index}", title=f"{query} {index}") for index in range(limit)]


def build(tmp_path, bus, runner, provider, limit=5):
    return SearchService(
        provider=provider,
        runner=runner,
        bus=bus,
        cache=TtlCache(JsonStore(tmp_path / "search.json")),
        limit=limit,
    )


def test_search_publishes_results(tmp_path, bus, runner):
    provider = FakeProvider()
    service = build(tmp_path, bus, runner, provider)
    completed = Recorder(bus, "search.completed")

    service.search("lofi")

    assert provider.calls == [("lofi", 5)]
    assert len(completed.last()["tracks"]) == 5
    assert completed.last()["cached"] is False


def test_search_is_cached(tmp_path, bus, runner):
    provider = FakeProvider()
    service = build(tmp_path, bus, runner, provider)
    completed = Recorder(bus, "search.completed")

    service.search("lofi")
    service.search("lofi")

    assert len(provider.calls) == 1
    assert completed.last()["cached"] is True


def test_query_whitespace_is_normalised(tmp_path, bus, runner):
    provider = FakeProvider()
    service = build(tmp_path, bus, runner, provider)
    service.search("  lofi   beats ")
    assert provider.calls[0][0] == "lofi beats"


def test_empty_query_returns_no_results(tmp_path, bus, runner):
    provider = FakeProvider()
    service = build(tmp_path, bus, runner, provider)
    completed = Recorder(bus, "search.completed")
    service.search("   ")
    assert provider.calls == []
    assert completed.last()["tracks"] == []


def test_failure_publishes_error_and_toast(tmp_path, bus, runner):
    provider = FakeProvider()
    provider.fail = True
    service = build(tmp_path, bus, runner, provider)
    failed = Recorder(bus, "search.failed")
    toasts = Recorder(bus, "toast")

    service.search("boom")

    assert failed.last()["message"] == "quota dépassé"
    assert toasts.last()["kind"] == "error"


def test_clear_cache_forces_a_new_search(tmp_path, bus, runner):
    provider = FakeProvider()
    service = build(tmp_path, bus, runner, provider)
    service.search("lofi")
    service.clear_cache()
    service.search("lofi")
    assert len(provider.calls) == 2


@pytest.mark.parametrize("query", ["a", "b"])
def test_limit_is_forwarded(tmp_path, bus, runner, query):
    provider = FakeProvider()
    service = build(tmp_path, bus, runner, provider, limit=12)
    service.search(query)
    assert provider.calls[-1] == (query, 12)
