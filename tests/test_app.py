from pathlib import Path

from streamlit.testing.v1 import AppTest

from champions.providers import HTTP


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
