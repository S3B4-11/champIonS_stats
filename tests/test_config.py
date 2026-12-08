import os
import stat

from champions import config


def test_private_env_created_without_overwriting_secrets(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "ROOT", tmp_path)
    (tmp_path / ".env.example").write_text("SOCCERS_API_KEY=\nFOOTBALL_DATA_TOKEN=\n")
    assert config.init_private_env()
    private = tmp_path / ".env"
    if os.name != "nt":
        assert stat.S_IMODE(private.stat().st_mode) == 0o600
    private.write_text("do-not-overwrite")
    assert not config.init_private_env()
    assert private.read_text() == "do-not-overwrite"
