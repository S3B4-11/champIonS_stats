from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

from champions.config import ROOT
from champions.model import Bundle, train
from champions.providers import HTTP
from champions.storage import Store


def test_public_app_runs_without_api_calls_or_secret_inputs(monkeypatch, tmp_path):
    monkeypatch.setenv("CHAMPIONS_DB", str(tmp_path / "public.sqlite"))

    def forbidden(*args, **kwargs):
        raise AssertionError("La app pública no debe consultar APIs.")

    monkeypatch.setattr(HTTP, "get", forbidden)
    app = AppTest.from_file(
        Path(__file__).resolve().parents[1] / "streamlit_app.py", default_timeout=45
    ).run()
    assert not app.exception
    assert app.title
    assert len(app.tabs) == 4
    assert len(app.text_input) == 0
    # La simulación funciona y tiene probabilidades; el calendario no se inventa.
    assert any(m.label == "Gana local" for m in app.metric)
    assert any("pendiente" in h.value.lower() for h in app.subheader)


def test_upcoming_and_simulation_downloads_can_render_together(monkeypatch, tmp_path):
    path = tmp_path / "with_calendar.sqlite"
    monkeypatch.setenv("CHAMPIONS_DB", str(path))
    store = Store(path)
    store.upsert(pd.read_csv(ROOT / "data" / "sample_champions.csv"))
    date = pd.Timestamp.now(tz="UTC").floor("D") + pd.Timedelta(days=1, hours=20)
    store.upsert(
        pd.DataFrame(
            [
                {
                    "date": date,
                    "competition": "CL",
                    "home": "real madrid",
                    "away": "bayern munich",
                    "status": "SCHEDULED",
                }
            ]
        )
    )
    fresh_bundle = train(store.matches(), store)
    monkeypatch.setattr(Bundle, "load", staticmethod(lambda _: fresh_bundle))

    def forbidden(*args, **kwargs):
        raise AssertionError("La interfaz pública no debe consultar APIs.")

    monkeypatch.setattr(HTTP, "get", forbidden)
    app = AppTest.from_file(ROOT / "streamlit_app.py", default_timeout=45).run()
    assert not app.exception
    assert len([m for m in app.metric if m.label == "Gana local"]) == 2
    downloads = app.get("download_button")
    assert len(downloads) >= 3
    identifiers = [item.proto.id for item in downloads]
    assert len(set(identifiers)) == len(identifiers)
    assert any(m.label == "Acierto 1X2 en prueba" for m in app.metric)
    assert any("Total estimado" in frame.value.columns for frame in app.dataframe)
    # Los cambios de widgets vuelven a ejecutar todos los tabs sin colisiones.
    app.checkbox[0].check().run()
    assert not app.exception
