import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from champions import cloud, config
from champions.config import CredentialError
from champions.storage import Store


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setattr(cloud, "cloud_sync_enabled", lambda: True)
    monkeypatch.setattr(cloud, "credential", lambda _: "PRIVATE_TEST_VALUE")


def test_cloud_is_opt_in_and_missing_keys_never_call_api(monkeypatch, tmp_path):
    store = Store(tmp_path / "cloud.sqlite")

    def forbidden(*args):
        pytest.fail("No debe llamar proveedores sin activación y claves.")

    monkeypatch.setattr(cloud, "sync", forbidden)
    monkeypatch.setattr(cloud, "cloud_sync_enabled", lambda: False)
    assert cloud.sync_cloud(store)["state"] == "disabled"
    monkeypatch.setattr(cloud, "cloud_sync_enabled", lambda: True)

    def missing(_):
        raise CredentialError("clave", "sin valor", "missing_value")

    monkeypatch.setattr(cloud, "credential", missing)
    assert cloud.sync_cloud(store)["state"] == "missing_credentials"


def test_cloud_reservation_is_shared_and_refresh_is_bounded(enabled, monkeypatch, tmp_path):
    store = Store(tmp_path / "cloud.sqlite")
    calls = []

    def fetch(store, args):
        calls.append(args)
        return [{"ok": True, "provider": "football-data.org", "matches": 10}]

    monkeypatch.setattr(cloud, "sync", fetch)
    assert cloud.sync_cloud(store, clock=lambda: 1000)["attempted"]
    assert not cloud.sync_cloud(Store(store.path), clock=lambda: 1001)["attempted"]
    assert not cloud.sync_cloud(store, clock=lambda: 1000 + cloud.SYNC_INTERVAL - 1)["attempted"]
    assert cloud.sync_cloud(store, clock=lambda: 1000 + cloud.SYNC_INTERVAL)["attempted"]
    assert len(calls) == 2
    assert calls[0].history_seasons == 5
    assert calls[0].context_matches == 5


def test_two_visitors_do_not_start_two_downloads(enabled, monkeypatch, tmp_path):
    store = Store(tmp_path / "cloud.sqlite")
    started, release = Event(), Event()
    calls = []

    def fetch(*args):
        calls.append(1)
        started.set()
        assert release.wait(timeout=10)
        return [{"ok": True, "provider": "soccersapi", "seasons": [{"matches": 2}]}]

    monkeypatch.setattr(cloud, "sync", fetch)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(cloud.sync_cloud, store, clock=lambda: 1000)
        try:
            assert started.wait(timeout=5)
            second = pool.submit(cloud.sync_cloud, Store(store.path), clock=lambda: 1000).result(
                timeout=5
            )
            assert second["state"] == "updating"
            assert not second["attempted"]
        finally:
            release.set()
        assert first.result(timeout=5)["state"] == "ready"
    assert calls == [1]


def test_failure_preserves_data_and_does_not_reflect_exception(
    enabled, monkeypatch, tmp_path, history
):
    store = Store(tmp_path / "cloud.sqlite")
    store.upsert(history)

    def fail(*args):
        raise RuntimeError("PRIVATE_TEST_VALUE must not be displayed")

    monkeypatch.setattr(cloud, "sync", fail)
    result = cloud.sync_cloud(store, clock=lambda: 1000)
    assert result["state"] == "failed"
    assert len(store.matches()) == len(history)
    assert not cloud.sync_cloud(store, clock=lambda: 1001)["attempted"]
    with store.connect() as con:
        saved = con.execute("SELECT payload FROM cloud_state").fetchone()[0]
    assert "PRIVATE_TEST" not in saved + json.dumps(result)


def test_partial_access_keeps_good_provider_and_only_whitelisted_diagnostics(
    enabled, monkeypatch, tmp_path
):
    monkeypatch.setattr(
        cloud,
        "sync",
        lambda *args: [
            {
                "ok": False,
                "provider": "soccersapi",
                "reason_code": "competition_not_allowed",
                "reason": "PRIVATE_TEST_RAW_BODY",
            },
            {
                "ok": True,
                "provider": "football-data.org",
                "matches": 10,
                "plan": "PRIVATE_TEST_PLAN",
            },
        ],
    )
    result = cloud.sync_cloud(Store(tmp_path / "cloud.sqlite"))
    assert result["state"] == "partial"
    assert result["providers"] == ["football-data.org"]
    assert result["errors"] == ["competition_not_allowed"]
    assert "PRIVATE_TEST" not in json.dumps(result)


def test_cloud_flag_reads_boolean_private_toml(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.delenv("CHAMPIONS_AUTO_SYNC", raising=False)
    (tmp_path / ".streamlit").mkdir()
    p = tmp_path / ".streamlit" / "secrets.toml"
    p.write_text("CHAMPIONS_AUTO_SYNC = true")
    assert config.cloud_sync_enabled()
    p.write_text("CHAMPIONS_AUTO_SYNC = false")
    assert not config.cloud_sync_enabled()


def test_cloud_app_gets_real_calendar_and_reuses_download_on_widget_rerun(
    enabled, monkeypatch, tmp_path, history
):
    filename = config.ROOT / "streamlit_app.py"
    monkeypatch.setattr(config, "ROOT", tmp_path)
    path = tmp_path / "cloud.sqlite"
    monkeypatch.setenv("CHAMPIONS_DB", str(path))
    Store(path).upsert(history)
    calls = []

    def fetch(store, args):
        calls.append(1)
        store.upsert(
            pd.DataFrame(
                [
                    dict(
                        date=pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=2),
                        home="alpha",
                        away="beta",
                        competition="CL",
                        status="SCHEDULED",
                        source="football-data.org",
                    )
                ]
            )
        )
        return [{"ok": True, "provider": "football-data.org", "matches": 1}]

    monkeypatch.setattr(cloud, "sync", fetch)
    app = AppTest.from_file(filename, default_timeout=45).run()
    assert not app.exception
    assert any(s.label == "Partido" for s in app.selectbox)
    assert (tmp_path / "artifacts" / "model.joblib").exists()
    app.checkbox[0].check().run()
    assert not app.exception
    assert calls == [1]
