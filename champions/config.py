"""Credenciales exclusivamente en el servidor; nunca se incluyen en los resultados."""

from __future__ import annotations

import os
import stat
import tomllib
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
SECRET_NAMES = ("SOCCERS_API_KEY", "FOOTBALL_DATA_TOKEN")


def load_settings() -> None:
    # Rutas explícitas: no busca archivos .env en carpetas superiores.
    load_dotenv(ROOT / ".env", override=False)
    local = ROOT / ".streamlit" / "secrets.toml"
    if local.is_file():
        values = tomllib.loads(local.read_text(encoding="utf-8"))
        for name in (*SECRET_NAMES, "CHAMPIONS_DB", "SOCCERS_DAILY_BUDGET"):
            if name in values:
                os.environ.setdefault(name, str(values[name]))


def credential(name: str) -> str:
    load_settings()
    value = os.environ.get(name, "").strip()
    if not value or value.lower().startswith(("pega_", "tu_", "reemplaza_")):
        raise ValueError(f"Configura {name} en .env o en los secretos del servidor.")
    if any(c.isspace() for c in value):
        raise ValueError(f"{name} contiene espacios. Revisa su configuración privada.")
    return value


def database_path() -> Path:
    load_settings()
    value = Path(os.environ.get("CHAMPIONS_DB", "data/champions.sqlite"))
    return value if value.is_absolute() else ROOT / value


def init_private_env() -> bool:
    """Crea .env con permiso 600 donde el sistema lo permita; no sobrescribe claves."""
    target = ROOT / ".env"
    if target.exists():
        return False
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, stat.S_IRUSR | stat.S_IWUSR)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write((ROOT / ".env.example").read_text(encoding="utf-8"))
    return True
