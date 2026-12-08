"""Credenciales exclusivamente en el servidor; nunca se incluyen en los resultados."""

from __future__ import annotations

import os
import stat
import tomllib
from io import StringIO
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
SECRET_NAMES = ("SOCCERS_API_KEY", "FOOTBALL_DATA_TOKEN")
SETTING_NAMES = ("CHAMPIONS_DB", "SOCCERS_DAILY_BUDGET")


class CredentialError(ValueError):
    """Causa local segura: nunca contiene el valor de una credencial."""

    def __init__(self, name: str, reason: str, code: str):
        self.code = code
        super().__init__(f"{name}: {reason}")


def _private_values() -> dict:
    values = {}
    local = ROOT / ".streamlit" / "secrets.toml"
    try:
        if local.is_file():
            values.update(tomllib.loads(local.read_text(encoding="utf-8-sig")))
        path = ROOT / ".env"
        if path.is_file():
            raw = path.read_bytes()
            encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
            # BOM de Bloc de notas y claves con $ se leen literalmente, sin interpolarlas.
            parsed = dotenv_values(stream=StringIO(raw.decode(encoding)), interpolate=False)
            values.update({key: value for key, value in parsed.items() if value is not None})
    except (OSError, UnicodeError, tomllib.TOMLDecodeError):
        raise CredentialError(
            "Configuración",
            "no se pudo leer .env o secrets.toml; guárdalo como UTF-8 y revisa su formato.",
            "unreadable_file",
        ) from None
    return values


def _placeholder(value: str) -> bool:
    return value.lower().startswith(("pega_", "tu_clave", "tu_token", "reemplaza_", "aqui_tu_"))


def _selected(name: str, private: dict) -> tuple[str, str]:
    inherited = str(os.environ.get(name, "")).strip()
    # Una variable heredada vacía o de ejemplo no oculta una clave local real.
    if inherited and not _placeholder(inherited):
        return inherited, "variable de entorno"
    local = private.get(name)
    if local is not None:
        return str(local).strip(), ".env / secrets.toml"
    return inherited, "variable de entorno" if name in os.environ else "sin configurar"


def load_settings() -> None:
    # No copia claves al entorno ni busca archivos privados en carpetas superiores.
    values = _private_values()
    for name in SETTING_NAMES:
        if not os.environ.get(name) and values.get(name) is not None:
            os.environ[name] = str(values[name])


def _validate(name: str, value: str):
    if not value:
        raise CredentialError(
            name,
            "no tiene valor en el .env de esta carpeta. "
            "Guarda las claves reales con sus nombres exactos.",
            "missing_value",
        )
    if _placeholder(value):
        raise CredentialError(
            name,
            "todavía contiene el texto de ejemplo. "
            "Reemplaza todo el texto entre comillas por tu clave real.",
            "placeholder",
        )
    if any(c.isspace() for c in value):
        raise CredentialError(
            name,
            "contiene espacios o saltos de línea. "
            "Pega únicamente la clave, sin instrucciones ni prefijos.",
            "whitespace",
        )


def credential(name: str) -> str:
    if name not in SECRET_NAMES:
        raise ValueError("Nombre de credencial no reconocido.")
    load_settings()
    value, _ = _selected(name, _private_values())
    _validate(name, value)
    return value


def configuration_status() -> dict:
    """Diagnóstico local sin red, claves, longitudes ni fragmentos identificables."""
    report = {
        "carpeta_proyecto": str(ROOT),
        "archivo_esperado": str(ROOT / ".env"),
        "env_existe": (ROOT / ".env").is_file(),
        "posibles_nombres_incorrectos": [
            n for n in (".env.txt", ".env.env") if (ROOT / n).is_file()
        ],
        "claves": {},
    }
    try:
        private = _private_values()
    except CredentialError as error:
        report.update(listo=False, error=str(error))
        return report
    for name in SECRET_NAMES:
        value, origin = _selected(name, private)
        try:
            _validate(name, value)
            report["claves"][name] = {
                "leida": True,
                "origen": origin,
                "estado": "Leída; falta comprobarla con el proveedor.",
            }
        except CredentialError as error:
            report["claves"][name] = {"leida": False, "codigo": error.code, "estado": str(error)}
    report["listo"] = all(x["leida"] for x in report["claves"].values())
    return report


def database_path() -> Path:
    load_settings()
    value = Path(os.environ.get("CHAMPIONS_DB", "data/champions.sqlite"))
    return value if value.is_absolute() else ROOT / value


def cloud_sync_enabled() -> bool:
    value, _ = _selected("CHAMPIONS_AUTO_SYNC", _private_values())
    return value.lower() in {"true", "1", "yes"}


def init_private_env() -> bool:
    """Crea .env con permiso 600 donde el sistema lo permita; no sobrescribe claves."""
    target = ROOT / ".env"
    if target.exists():
        return False
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, stat.S_IRUSR | stat.S_IWUSR)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write((ROOT / ".env.example").read_text(encoding="utf-8"))
    return True
