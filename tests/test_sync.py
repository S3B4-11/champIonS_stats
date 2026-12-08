from argparse import Namespace

import httpx
import pytest

from champions import cli
from champions.providers import HTTP, ProviderError, SoccersAPI
from champions.storage import Store


def arguments(provider="both"):
    return Namespace(
        provider=provider,
        season_ids="1",
        history_seasons=1,
        context_matches=0,
        competitions="CL,PL",
        season=None,
    )


def test_one_provider_failure_does_not_block_other_provider(monkeypatch, tmp_path):
    closed = []

    class Blocked:
        def __init__(self, store):
            pass

        def access(self):
            return {"champions_enabled": False}

        def close(self):
            closed.append("soccers")

    class Available:
        def __init__(self, store):
            pass

        def sync(self, competition, season):
            if competition == "PL":
                raise ProviderError("Recurso no permitido.")
            return {"provider": "football-data.org", "competition": competition, "matches": 144}

        def close(self):
            closed.append("football")

    monkeypatch.setattr(cli, "SoccersAPI", Blocked)
    monkeypatch.setattr(cli, "FootballData", Available)
    result = cli.sync(Store(tmp_path / "test.sqlite"), arguments())
    assert cli.sync_has_data(result)
    assert result[0]["reason_code"] == "competition_not_allowed"
    assert result[1]["ok"] and result[1]["matches"] == 144
    assert not result[2]["ok"]
    assert closed == ["soccers", "football"]


def test_no_data_does_not_count_as_success():
    assert not cli.sync_has_data([{"ok": True, "matches": 0}, {"ok": False}])
    assert cli.sync_has_data([{"ok": True, "seasons": [{"matches": 144}]}])


@pytest.mark.parametrize(
    "message,reason",
    [
        ("League not available for your plan.", "competition_not_allowed"),
        ("Endpoint not available for your plan.", "endpoint_not_allowed"),
        ("Include not available for your plan.", "include_not_allowed"),
        ("PRIVATE_TEST_SECRET_ECHO", None),
    ],
)
def test_403_reason_is_allowlisted_without_exposing_arbitrary_body(tmp_path, message, reason):
    client = HTTP(
        Store(tmp_path / "errors.sqlite"),
        "soccersapi",
        "https://example.test",
        interval=0,
        transport=httpx.MockTransport(
            lambda _: httpx.Response(
                403, json={"meta": {"msg": message}, "token": "PRIVATE_TEST_SECRET_ECHO"}
            )
        ),
    )
    with pytest.raises(ProviderError) as error:
        client.get("/fixtures/", {"t": "season"})
    assert error.value.reason_code == reason
    assert error.value.status_code == 403
    assert "PRIVATE_TEST_SECRET_ECHO" not in str(error.value)
    client.close()


def test_account_access_refreshes_catalog_after_league_selection(monkeypatch, tmp_path):
    monkeypatch.setenv("SOCCERS_API_KEY", "PRIVATE_TEST_ACCOUNT_KEY")
    calls = []

    def handler(request):
        calls.append(str(request.url))
        selected = [{"id": 539, "name": "UEFA Champions League"}] if len(calls) > 1 else []
        return httpx.Response(200, json={"data": selected, "meta": {"pages": 1, "plan": "Free"}})

    client = SoccersAPI(Store(tmp_path / "catalog.sqlite"), transport=httpx.MockTransport(handler))
    client.http.interval = 0
    assert not client.access()["champions_enabled"]
    assert client.access()["champions_enabled"]
    assert len(calls) == 2
    assert "PRIVATE_TEST_ACCOUNT_KEY" not in str(client.access())
    client.close()
