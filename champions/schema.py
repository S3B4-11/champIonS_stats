"""Contrato común: estadísticas a los 90 minutos, incluidos los descuentos."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import datetime, timezone

import numpy as np
import pandas as pd

TARGETS = ("goals", "corners", "yellow_cards", "red_cards", "shots", "shots_on_target")
LABELS = {
    "goals": "Goles",
    "corners": "Córners",
    "yellow_cards": "Amarillas",
    "red_cards": "Rojas",
    "shots": "Remates",
    "shots_on_target": "Remates al arco",
}
STAT_COLUMNS = [f"{side}_{target}" for target in TARGETS for side in ("home", "away")]
ALIASES = {
    "bayern munchen": "bayern munich",
    "bayern munich": "bayern munich",
    "internazionale milano": "inter",
    "internazionale": "inter",
    "paris saint germain": "psg",
    "paris saint-germain": "psg",
    "club atletico de madrid": "atletico madrid",
    "atletico de madrid": "atletico madrid",
    "sport lisboa e benfica": "benfica",
    "benfica lisboa": "benfica",
    "sporting clube de portugal": "sporting cp",
    "sporting lisbon": "sporting cp",
    "sporting clube de braga": "braga",
    "sporting braga": "braga",
    "bayer 04 leverkusen": "bayer leverkusen",
    "red bull salzburg": "salzburg",
    "rb salzburg": "salzburg",
    "feyenoord rotterdam": "feyenoord",
    "olympique marseille": "marseille",
    "olympique de marseille": "marseille",
    "olympique lyonnais": "lyon",
    "psv eindhoven": "psv",
    "club brugge kv": "club brugge",
    "kobenhavn": "copenhagen",
    "sparta praha": "sparta prague",
    "slavia praha": "slavia prague",
    "shakhtar donetsk": "shakhtar donetsk",
    "crvena zvezda": "red star belgrade",
    "galatasaray sk": "galatasaray",
    "gnk dinamo zagreb": "dinamo zagreb",
    "bsc young boys": "young boys",
    "atalanta bc": "atalanta",
    "real madrid cf": "real madrid",
    "villarreal cf": "villarreal",
    "athletic club": "athletic bilbao",
    "athletic club bilbao": "athletic bilbao",
    "bologna 1909": "bologna",
    "ss lazio": "lazio",
    "ssc napoli": "napoli",
    "as monaco": "monaco",
    "lille osc": "lille",
}


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def team_key(value: str) -> str:
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode()
    text = re.sub(r"\s+", " ", text.lower().replace("-", " ")).strip()
    text = re.sub(r"^(?:fc|ac|afc|fk)\s+|\s+(?:fc|cf|afc)$", "", text).strip()
    return ALIASES.get(text, text)


def match_id(competition: str, date: str, home: str, away: str) -> str:
    raw = f"{competition}|{str(date)[:10]}|{team_key(home)}|{team_key(away)}"
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


def normalize_matches(frame: pd.DataFrame) -> pd.DataFrame:
    """No convierte ausencias a ceros ni resultados de prórroga a resultados de 90'."""
    f = frame.copy()
    required = {"date", "home", "away", "competition", "status"}
    if missing := required - set(f):
        raise ValueError(f"Faltan columnas: {', '.join(sorted(missing))}")
    if f.empty:
        raise ValueError("El archivo no contiene partidos.")
    f["date"] = pd.to_datetime(f["date"], utc=True, errors="raise")
    if f[["home", "away", "competition", "status"]].isna().any().any():
        raise ValueError("Equipo, competición y estado no pueden ser nulos.")
    f["home"] = f.home.map(team_key)
    f["away"] = f.away.map(team_key)
    if (f.home == f.away).any() or f.home.eq("").any() or f.away.eq("").any():
        raise ValueError("Los equipos deben ser distintos y tener nombre.")
    f["status"] = f.status.str.upper()
    if not f.status.isin(["FINISHED", "SCHEDULED", "POSTPONED", "CANCELLED"]).all():
        raise ValueError("Estado desconocido.")
    for col in STAT_COLUMNS:
        f[col] = pd.to_numeric(f[col], errors="raise") if col in f else np.nan
        valid = f[col].dropna()
        if ((valid < 0) | ~np.isfinite(valid) | (valid % 1 != 0)).any():
            raise ValueError(f"{col} debe contener conteos enteros no negativos.")
    finished = f.status.eq("FINISHED")
    if f.loc[finished, ["home_goals", "away_goals"]].isna().any().any():
        raise ValueError("Un partido finalizado requiere goles a los 90 minutos.")
    for side in ("home", "away"):
        if (f[f"{side}_shots_on_target"] > f[f"{side}_shots"]).any():
            raise ValueError("Los remates al arco no pueden superar los remates totales.")
    defaults = {
        "neutral": False,
        "stage": "UNKNOWN",
        "source": "csv",
        "season": "",
        "observed_at": now_utc(),
        "external_id": "",
    }
    for col, value in defaults.items():
        if col not in f:
            f[col] = value
        f[col] = f[col].fillna(value)
    if not f.neutral.astype(str).str.lower().isin(["true", "false", "0", "1"]).all():
        raise ValueError("neutral debe ser true/false o 1/0.")
    f["neutral"] = f.neutral.astype(str).str.lower().isin(["true", "1"])
    f["id"] = [
        match_id(c, d, h, a)
        for c, d, h, a in zip(f.competition, f.date.astype(str), f.home, f.away, strict=True)
    ]
    if f.id.duplicated().any():
        raise ValueError("Hay partidos duplicados en la misma importación.")
    return f.sort_values(["date", "id"]).reset_index(drop=True)
