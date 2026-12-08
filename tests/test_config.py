import os
import stat

import pytest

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


@pytest.fixture
def private_config(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "ROOT", tmp_path)
    for name in config.SECRET_NAMES:
        monkeypatch.delenv(name, raising=False)
    return tmp_path


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16"])
def test_windows_encodings_read_both_keys(private_config, encoding):
    private_config.joinpath(".env").write_text(
        'SOCCERS_API_KEY="PRIVATE_TEST_SOCCERS"\nFOOTBALL_DATA_TOKEN="PRIVATE_TEST_FOOTBALL"\n',
        encoding=encoding,
    )
    assert config.credential("SOCCERS_API_KEY") == "PRIVATE_TEST_SOCCERS"
    assert config.credential("FOOTBALL_DATA_TOKEN") == "PRIVATE_TEST_FOOTBALL"


def test_empty_inherited_variable_does_not_hide_local_key(private_config, monkeypatch):
    monkeypatch.setenv("SOCCERS_API_KEY", "")
    private_config.joinpath(".env").write_text("SOCCERS_API_KEY=PRIVATE_TEST_SOCCERS\n")
    assert config.credential("SOCCERS_API_KEY") == "PRIVATE_TEST_SOCCERS"


def test_reediting_file_does_not_keep_old_key_in_process(private_config):
    path = private_config / ".env"
    path.write_text("SOCCERS_API_KEY=PRIVATE_TEST_OLD\n")
    assert config.credential("SOCCERS_API_KEY") == "PRIVATE_TEST_OLD"
    path.write_text("SOCCERS_API_KEY=PRIVATE_TEST_NEW\n")
    assert config.credential("SOCCERS_API_KEY") == "PRIVATE_TEST_NEW"
    assert "SOCCERS_API_KEY" not in os.environ


def test_credential_dollar_is_literal(private_config, monkeypatch):
    monkeypatch.setenv("OTHER_TEST_VARIABLE", "unexpected")
    private_config.joinpath(".env").write_text(
        "SOCCERS_API_KEY='PRIVATE_TEST_${OTHER_TEST_VARIABLE}'\n"
    )
    assert config.credential("SOCCERS_API_KEY") == "PRIVATE_TEST_${OTHER_TEST_VARIABLE}"


def test_diagnostic_never_displays_keys_or_fragments(private_config):
    private_config.joinpath(".env").write_text(
        "SOCCERS_API_KEY=PRIVATE_TEST_SOCCERS\nFOOTBALL_DATA_TOKEN=PRIVATE_TEST_FOOTBALL\n"
    )
    result = config.configuration_status()
    assert result["listo"]
    assert "PRIVATE_TEST" not in str(result)
    assert "longitud" not in str(result)


def test_diagnostic_reports_wrong_extension_without_reading_it(private_config):
    private_config.joinpath(".env.txt").write_text("PRIVATE_TEST_VALUE_SHOULD_NOT_BE_READ")
    result = config.configuration_status()
    assert not result["env_existe"]
    assert result["posibles_nombres_incorrectos"] == [".env.txt"]
    assert not result["listo"]
    assert "PRIVATE_TEST" not in str(result)


def test_placeholder_and_missing_are_distinguished(private_config):
    private_config.joinpath(".env").write_text("SOCCERS_API_KEY=PEGA_TU_CLAVE_REAL_AQUI\n")
    result = config.configuration_status()
    assert result["claves"]["SOCCERS_API_KEY"]["codigo"] == "placeholder"
    assert result["claves"]["FOOTBALL_DATA_TOKEN"]["codigo"] == "missing_value"


def test_cli_diagnostic_does_not_call_network(private_config, monkeypatch, capsys):
    from champions.cli import main
    from champions.providers import HTTP

    private_config.joinpath(".env").write_text(
        "SOCCERS_API_KEY=PRIVATE_TEST_SOCCERS\nFOOTBALL_DATA_TOKEN=PRIVATE_TEST_FOOTBALL\n"
    )

    def forbidden(*args, **kwargs):
        raise AssertionError("No se debe consultar la red para revisar el archivo local.")

    monkeypatch.setattr(HTTP, "get", forbidden)
    main(["diagnose"])
    output = capsys.readouterr().out
    assert '"listo": true' in output
    assert "PRIVATE_TEST" not in output


def test_audit_missing_keys_explains_local_cause_and_stops(private_config, monkeypatch, capsys):
    from champions.cli import main
    from champions.providers import HTTP

    monkeypatch.chdir(private_config)
    monkeypatch.setenv("CHAMPIONS_DB", str(private_config / "audit.sqlite"))

    def forbidden(*args, **kwargs):
        raise AssertionError("Sin claves no debe haber llamadas a proveedores.")

    monkeypatch.setattr(HTTP, "get", forbidden)
    with pytest.raises(SystemExit) as error:
        main(["audit"])
    assert error.value.code == 2
    output = capsys.readouterr().out
    assert "configuracion_local" in output
    assert "missing_value" in output
