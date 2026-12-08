import json

import httpx
import pytest

from champions.providers import HTTP, ProviderError, normalized_context
from champions.storage import Store


def test_secret_is_header_only_and_never_cached(tmp_path):
    token = "PRIVATE_TEST_VALUE"
    seen = []

    def handler(request):
        assert token not in str(request.url)
        assert request.headers["Authorization"] == "Bearer " + token
        seen.append(request)
        return httpx.Response(200, json={"data": [1]})

    store = Store(tmp_path / "test.sqlite")
    client = HTTP(
        store,
        "mock",
        "https://example.test",
        {"Authorization": "Bearer " + token},
        interval=0,
        transport=httpx.MockTransport(handler),
    )
    assert client.get("/fixtures", {"t": "season"}) == {"data": [1]}
    client.get("/fixtures", {"t": "season"})
    assert len(seen) == 1
    with store.connect() as con:
        cache = str(con.execute("SELECT * FROM http_cache").fetchall())
    assert token not in cache
    client.close()


def test_remote_error_never_exposes_echoed_key(tmp_path):
    token = "VERY_PRIVATE_TEST_VALUE"
    client = HTTP(
        Store(tmp_path / "test.sqlite"),
        "mock",
        "https://example.test",
        interval=0,
        transport=httpx.MockTransport(lambda _: httpx.Response(401, text=token)),
    )
    with pytest.raises(ProviderError) as error:
        client.get("/test")
    assert token not in str(error.value)
    assert "401" in str(error.value)
    client.close()


def test_reflected_key_in_success_response_is_redacted(tmp_path):
    token = "PRIVATE_TEST_SECRET"
    client = HTTP(
        Store(tmp_path / "success.sqlite"),
        "mock",
        "https://example.test",
        {"Authorization": "Bearer " + token},
        interval=0,
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json={"echo": token})),
    )
    assert token not in str(client.get("/test"))
    client.close()


def test_keys_in_query_are_rejected(tmp_path):
    client = HTTP(
        Store(tmp_path / "test.sqlite"),
        "mock",
        "https://example.test",
        interval=0,
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json={})),
    )
    with pytest.raises(ValueError, match="URL"):
        client.get("/test", {"api_key": "private"})
    client.close()


def test_daily_budget_is_shared_across_clients(tmp_path):
    store = Store(tmp_path / "test.sqlite")
    store.reserve_request("mock", 1)
    with pytest.raises(RuntimeError, match="agotado"):
        Store(tmp_path / "test.sqlite").reserve_request("mock", 1)


def test_market_probabilities_remove_margin_and_missing_injuries_unknown():
    odds = {
        "data": [
            {
                "id": 1,
                "bookmakers": [{"odds": {"data": {"home": "2.0", "draw": "3.0", "away": "4.0"}}}],
            }
        ]
    }
    injuries = {"data": {"home": {"types": {"injuries": [], "suspension": []}}}}
    result = normalized_context(injuries, odds)
    assert "home_absences" not in result
    assert sum(result[k] for k in ["market_home", "market_draw", "market_away"]) == pytest.approx(1)
    json.dumps(result, allow_nan=False)
