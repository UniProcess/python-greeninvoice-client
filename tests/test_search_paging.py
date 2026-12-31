""" `get_all` must return every search result exactly once, including when the last page is not full. """
import json

import httpx
import pytest
from yarl import URL

from giclient import SearchResultLimitError
from giclient.client import AsyncClientAPI
from giclient.services.shared import search
from giclient.services.shared.search import AsyncSearchMixin


class _FakeServer:
    """ Offsets pages the way Green Invoice does: (page - 1) * pageSize. """
    base_url = URL("https://example.invalid/api/v1")

    def __init__(self, total: int) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content)
            start = (body["page"] - 1) * body["pageSize"]
            items = [{"id": i} for i in range(total)][start:start + body["pageSize"]]
            return httpx.Response(200, json={"total": total, "items": items})

        self.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.mark.parametrize("total", [0, 1, 10, 11, 25, 30])
async def test_get_all_returns_every_result_once(total: int, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(search, "MAXIMUM_PAGE_SIZE", 10)
    results = await AsyncSearchMixin(_FakeServer(total))._get_all(endpoint="documents", search_fields={})
    assert [r["id"] for r in results] == list(range(total))


async def test_live_sandbox_get_all_with_partial_last_page(
        sandbox_client: AsyncClientAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    """ Read-only: page through real sandbox results with a small page size and compare with a single page. """
    fields = {"fromDate": "2020-01-01"}
    first = await sandbox_client.documents.search(raw=True, page=1, pageSize=500, **fields)
    total = first["total"]
    if total > 500 or total < 3:
        pytest.skip(f"need 3..500 sandbox documents, found {total}")
    expected = [d["id"] for d in first["items"]]
    size = next(s for s in range(2, total) if total % s and total // s >= 2 or s == total - 1)
    monkeypatch.setattr(search, "MAXIMUM_PAGE_SIZE", size)
    results = await sandbox_client.documents.search(get_all=True, **fields)
    print(f"total={total} page_size={size} last_page={total % size}")
    assert sorted(d["id"] for d in results) == sorted(expected)
    assert len({d["id"] for d in results}) == total


@pytest.mark.parametrize("endpoint", ["documents", "documents/payments"])
async def test_get_all_at_and_past_the_result_limit(endpoint: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(search, "MAXIMUM_PAGE_SIZE", 10)
    monkeypatch.setattr(search, "MAX_SEARCH_RESULTS", 30)
    client = AsyncSearchMixin(_FakeServer(30))
    assert len(await client._get_all(endpoint=endpoint, search_fields={})) == 30
    with pytest.raises(SearchResultLimitError) as error:
        await AsyncSearchMixin(_FakeServer(31))._get_all(endpoint=endpoint, search_fields={})
    assert (error.value.requested, error.value.limit) == (31, 30)


async def test_single_page_past_the_result_limit_is_not_sent() -> None:
    client = AsyncSearchMixin(_FakeServer(0))
    await client._search(endpoint="documents", search_fields={"page": 100, "pageSize": 100})
    with pytest.raises(SearchResultLimitError):
        await client._search(endpoint="documents", search_fields={"page": 101, "pageSize": 100})


async def test_other_endpoints_are_not_limited(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(search, "MAXIMUM_PAGE_SIZE", 10)
    monkeypatch.setattr(search, "MAX_SEARCH_RESULTS", 30)
    assert len(await AsyncSearchMixin(_FakeServer(31))._get_all(endpoint="items", search_fields={})) == 31
