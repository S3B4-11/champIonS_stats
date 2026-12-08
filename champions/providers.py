"""Adaptadores de datos documentados. Las claves viajan solo por cabeceras HTTPS."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone

import httpx
import numpy as np
import pandas as pd

from champions.config import credential
from champions.schema import STAT_COLUMNS, normalize_matches, now_utc, team_key
from champions.storage import Store


class ProviderError(RuntimeError):
    """Mensaje seguro: no incorpora URLs, cabeceras ni cuerpos remotos."""

    def __init__(self, message: str, *, status_code=None, reason_code=None):
        self.status_code = status_code
        self.reason_code = reason_code
        super().__init__(message)


class HTTP:
    def __init__(
        self,
        store: Store,
        provider: str,
        base: str,
        headers=None,
        budget=90,
        interval=0.3,
        transport=None,
    ):
        if not base.startswith("https://"):
            raise ValueError("Los proveedores requieren HTTPS.")
        self.store, self.provider, self.base = store, provider, base
        self.budget, self.interval, self.last = budget, interval, 0.0
        self._redact = [str(v).removeprefix("Bearer ") for v in (headers or {}).values()]
        self.client = httpx.Client(
            headers=headers or {}, timeout=30, follow_redirects=False, transport=transport
        )

    def get(self, path: str, params=None, ttl=3600, text=False):
        params = params or {}
        if any(k.lower() in {"apikey", "api_key", "token", "key"} for k in params):
            raise ValueError("Las credenciales no deben enviarse en la URL.")
        # La clave de caché no contiene credenciales; el cuerpo permanece solo en SQLite local.
        key = hashlib.sha256(
            json.dumps([self.provider, path, params], sort_keys=True).encode()
        ).hexdigest()
        cached = self.store.cache_get(key, ttl)
        if cached is not None:
            return cached
        self.store.reserve_request(self.provider, self.budget)
        time.sleep(max(0, self.interval - (time.monotonic() - self.last)))
        try:
            response = self.client.get(self.base + path, params=params)
            self.last = time.monotonic()
            if response.status_code != 200:
                reason = {
                    401: "Clave inválida o no activada.",
                    403: "Acceso denegado. Revisa las competiciones y recursos habilitados.",
                    404: "Recurso o temporada no disponible.",
                    429: "Límite de consultas del proveedor alcanzado.",
                }
                code = None
                if response.status_code == 403 and self.provider == "soccersapi":
                    # Solo mensajes documentados: nunca mostramos una respuesta arbitraria
                    # que pudiera reflejar credenciales u otra información de la cuenta.
                    allowed = {
                        "League not available for your plan.": (
                            "competition_not_allowed",
                            "Esta competición no está habilitada para tu cuenta.",
                        ),
                        "Endpoint not available for your plan.": (
                            "endpoint_not_allowed",
                            "La operación o un dato adicional no está habilitado.",
                        ),
                        "Include not available for your plan.": (
                            "include_not_allowed",
                            "Un dato adicional solicitado no está habilitado.",
                        ),
                    }
                    try:
                        msg = response.json().get("meta", {}).get("msg")
                    except (ValueError, AttributeError):
                        msg = None
                    if isinstance(msg, str) and msg in allowed:
                        code, reason[403] = allowed[msg]
                operations = {
                    ("/leagues/", "list"): "competiciones de la cuenta",
                    ("/leagues/", "info"): "detalle de Champions",
                    ("/fixtures/", "season"): "partidos y estadísticas de temporada",
                    ("/fixtures/", "match_sidelined"): "bajas previas",
                    ("/fixtures/", "match_odds"): "cuotas previas",
                }
                operation = operations.get((path, params.get("t")))
                suffix = f" Operación: {operation}." if operation else ""
                raise ProviderError(
                    f"{self.provider}: HTTP {response.status_code}. "
                    + reason.get(response.status_code, "Consulta rechazada.")
                    + suffix,
                    status_code=response.status_code,
                    reason_code=code,
                )
            payload = response.text if text else response.json()
        except (httpx.HTTPError, ValueError):
            raise ProviderError(
                f"{self.provider}: no fue posible obtener una respuesta válida."
            ) from None
        # Protección adicional si un proveedor llegara a reflejar una clave en una respuesta 200.
        serialized = json.dumps(payload)
        for secret in self._redact:
            if secret:
                serialized = serialized.replace(secret, "[REDACTED]")
        payload = json.loads(serialized)
        self.store.cache_put(key, payload)
        return payload

    def close(self):
        self.client.close()


def _pair(value):
    if value is None:
        return None
    match = re.fullmatch(r"\s*(\d+)\s*[-:]\s*(\d+)\s*", str(value))
    return tuple(map(int, match.groups())) if match else None


def parse_openfootball(text: str, season: str) -> tuple[pd.DataFrame, dict]:
    """Lee football.txt. En prórrogas exige marcador explícito de 90 minutos."""
    start = int(season[:4])
    months = {
        m: i
        for i, m in enumerate(
            ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1
        )
    }
    date = None
    stage, records, skipped = "UNKNOWN", [], []
    expected = re.search(r"# Matches\s+(\d+)", text)
    for line in text.splitlines():
        if line.startswith("▪"):
            stage = line[1:].strip()
        dm = re.match(
            r"\s*(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+(\w{3})\s+(\d+)(?:\s+(\d{4}))?\s*$", line
        )
        if dm:
            month, day = months[dm[1]], int(dm[2])
            year = int(dm[3]) if dm[3] else start + (month < 7)
            if season == "2019-20" and month == 8:
                year = 2020
            date = datetime(year, month, day, tzinfo=timezone.utc).isoformat()
        gm = re.match(
            r"\s*(?:\d{1,2}:\d{2}\s+)?(.+?)\s+\([A-Z]{3}\)\s+v\s+"
            r"(.+?)\s+\([A-Z]{3}\)\s*(.*)$",
            line,
        )
        if not gm:
            continue
        if date is None:
            raise ValueError("Partido sin fecha en el archivo OpenFootball.")
        home, away, scores = gm.groups()
        score90 = re.search(r"a\.e\.t\.\s*\((\d+-\d+),", scores)
        if "a.e.t." in scores or "pen." in scores:
            pair = _pair(score90[1]) if score90 else None
        else:
            result = re.match(r"(\d+-\d+)\b", scores)
            pair = _pair(result[1]) if result else None
        if pair is None:
            skipped.append(
                {
                    "date": date[:10],
                    "home": home.strip(),
                    "away": away.strip(),
                    "reason": "Sin resultado de 90 minutos inequívoco",
                }
            )
            continue
        # Corrección documentada: el TXT omite la marca de prórroga en este partido.
        # UEFA: https://www.uefa.com/newsfiles/UCL/2025/2044859_FR.pdf
        if (date[:10], team_key(home), team_key(away), pair) == (
            "2025-05-06",
            "inter",
            "barcelona",
            (4, 3),
        ):
            pair = (3, 3)
        neutral = bool(re.search(r"(?:^|,\s*)Final$", stage))
        neutral = neutral or (season == "2019-20" and date[:10] >= "2020-08-12")
        records.append(
            dict(
                date=date,
                home=home,
                away=away,
                home_goals=pair[0],
                away_goals=pair[1],
                neutral=neutral,
                stage=stage,
                season=season,
                competition="CL",
                status="FINISHED",
                source="openfootball",
            )
        )
    if not records:
        raise ValueError("No se encontraron resultados legibles.")
    return normalize_matches(pd.DataFrame(records)), {
        "season": season,
        "source": "openfootball",
        "parsed": len(records),
        "declared": int(expected[1]) if expected else None,
        "skipped": skipped,
        "sha256": hashlib.sha256(text.encode()).hexdigest(),
        "retrieved_at": now_utc(),
    }


def download_openfootball(store: Store, seasons: list[str]) -> list[dict]:
    reports = []
    client = HTTP(store, "openfootball", "https://raw.githubusercontent.com", budget=1000)
    try:
        for season in seasons:
            if not re.fullmatch(r"20\d{2}-\d{2}", season):
                raise ValueError("Formato de temporada: 2024-25.")
            path = f"/openfootball/champions-league/master/{season}/cl.txt"
            text = client.get(path, ttl=86400, text=True)
            frame, report = parse_openfootball(text, season)
            store.upsert(frame)
            report["url"] = client.base + path
            reports.append(report)
    finally:
        client.close()
    return reports


def normalize_football_data(payload: dict) -> pd.DataFrame:
    records = []
    for match in payload.get("matches", []):
        score = match.get("score", {})
        # fullTime puede incluir prórroga. regularTime evita contaminar las etiquetas.
        pair = (
            score.get("regularTime")
            if score.get("duration") in {"EXTRA_TIME", "PENALTY_SHOOTOUT"}
            else score.get("fullTime")
        )
        pair = pair or {}
        status = match.get("status")
        if status == "FINISHED" and any(pair.get(x) is None for x in ["home", "away"]):
            continue
        if status not in {"FINISHED", "SCHEDULED", "TIMED", "POSTPONED", "CANCELLED"}:
            continue
        stage = match.get("stage", "UNKNOWN")
        records.append(
            dict(
                external_id=str(match["id"]),
                date=match["utcDate"],
                home=match["homeTeam"]["name"],
                away=match["awayTeam"]["name"],
                competition=match.get("competition", {}).get("code", "CL"),
                season=str(match.get("season", {}).get("startDate", ""))[:4],
                status="SCHEDULED" if status == "TIMED" else status,
                home_goals=pair.get("home") if status == "FINISHED" else None,
                away_goals=pair.get("away") if status == "FINISHED" else None,
                stage=stage,
                neutral=stage == "FINAL",
                source="football-data.org",
            )
        )
    return normalize_matches(pd.DataFrame(records)) if records else pd.DataFrame()


def normalize_soccers(payload: dict) -> pd.DataFrame:
    records = []
    raw = payload.get("data", [])
    raw = [raw] if isinstance(raw, dict) and "id" in raw else raw
    if not isinstance(raw, list):
        raise ProviderError("soccersapi: estructura de partidos no reconocida.")
    stat_map = {
        "corners": "corners",
        "yellow_cards": "yellowcards",
        "red_cards": "redcards",
        "shots": "shots_total",
        "shots_on_target": "shots_on_target",
    }
    for match in raw:
        name = str(match.get("status_name", "")).lower()
        if name in {"finished", "after extra time", "after penalties", "ft", "aet", "pen"}:
            status = "FINISHED"
        elif name in {"not started", "scheduled", "ns"}:
            status = "SCHEDULED"
        elif name in {"postponed", "cancelled", "canceled"}:
            status = "POSTPONED" if name == "postponed" else "CANCELLED"
        else:
            continue
        scores = match.get("scores") or {}
        pair = _pair(scores.get("ft_score"))
        if status == "FINISHED" and pair is None:
            continue
        stage = str(match.get("stage_name") or "UNKNOWN")
        record = dict(
            date=match["time"]["datetime"] + "+00:00",
            external_id=str(match["id"]),
            home=match["teams"]["home"]["name"],
            away=match["teams"]["away"]["name"],
            competition="CL"
            if str(match["league"]["id"]) == "539"
            else f"soccers:{match['league']['id']}",
            season=match.get("season_name", ""),
            status=status,
            stage=stage,
            neutral=bool(re.fullmatch(r"final", stage, re.I)),
            source="soccersapi",
            home_goals=pair[0] if pair and status == "FINISHED" else None,
            away_goals=pair[1] if pair and status == "FINISHED" else None,
        )
        stats = {str(x["team_id"]): x for x in (match.get("stats") or [])}
        # Un agregado de 120' no permite saber córners/tarjetas/remates de 90'.
        overtime = bool(scores.get("et_score") or scores.get("ps_score"))
        for side in ["home", "away"]:
            values = stats.get(str(match["teams"][side]["id"]), {})
            for target, field in stat_map.items():
                value = values.get(field)
                record[f"{side}_{target}"] = (
                    value if status == "FINISHED" and not overtime else None
                )
        records.append(record)
    return normalize_matches(pd.DataFrame(records)) if records else pd.DataFrame()


def normalized_context(sidelined: dict | None, odds: dict | None) -> dict:
    out = {}
    if sidelined:
        for side in ["home", "away"]:
            types = (sidelined.get("data") or {}).get(side, {}).get("types")
            if isinstance(types, dict) and "injuries" in types and "suspension" in types:
                count = len(types["injuries"] or []) + len(types["suspension"] or [])
                # Una lista vacía también puede significar falta de cobertura: no inventar un cero.
                if count:
                    out[f"{side}_absences"] = count
    probabilities = []
    for market in (odds or {}).get("data", []):
        if str(market.get("id")) != "1":
            continue
        for book in market.get("bookmakers", []):
            data = book.get("odds", {}).get("data", {})
            if not isinstance(data, dict):
                continue
            try:
                values = np.array([float(data[k]) for k in ["home", "draw", "away"]])
                if np.isfinite(values).all() and (values > 1).all():
                    inv = 1 / values
                    probabilities.append(inv / inv.sum())
            except (KeyError, TypeError, ValueError):
                continue
    if probabilities:
        for name, value in zip(
            ["market_home", "market_draw", "market_away"],
            np.mean(probabilities, axis=0),
            strict=True,
        ):
            out[name] = float(value)
    return out


class SoccersAPI:
    def __init__(self, store: Store, transport=None):
        self.store = store
        self.http = HTTP(
            store,
            "soccersapi",
            "https://api.soccersapi.com/v2.2",
            {"Authorization": "Bearer " + credential("SOCCERS_API_KEY")},
            budget=int(os.environ.get("SOCCERS_DAILY_BUDGET", "90")),
            interval=1,
            transport=transport,
        )

    def leagues(self, refresh=False):
        first = self.http.get("/leagues/", {"t": "list", "page": 1}, ttl=0 if refresh else 86400)
        records = list(first.get("data") or [])
        pages = int(first.get("meta", {}).get("pages") or 1)
        if not 1 <= pages <= 50:
            raise ProviderError("soccersapi: paginación de competiciones fuera del límite local.")
        for page in range(2, pages + 1):
            payload = self.http.get(
                "/leagues/", {"t": "list", "page": page}, ttl=0 if refresh else 86400
            )
            records.extend(payload.get("data") or [])
        return {"data": records, "meta": first.get("meta", {})}

    def access(self):
        # Una selección cambiada en el panel debe comprobarse sin una caché antigua.
        payload = self.leagues(refresh=True)
        competitions = [
            {"id": str(item.get("id", "")), "name": item.get("name", "")}
            for item in payload["data"]
        ]
        return {
            "provider": "soccersapi",
            "plan": payload["meta"].get("plan"),
            "champions_enabled": any(c["id"] == "539" for c in competitions),
            "competitions": competitions,
        }

    def league(self, league_id: str = "539"):
        return self.http.get("/leagues/", {"t": "info", "id": league_id}, ttl=86400)

    def season(self, season_id: str):
        return self.http.get(
            "/fixtures/",
            {"t": "season", "season_id": season_id, "include": "stats", "utc": "0"},
            ttl=21600,
        )

    def sync(self, season_ids: list[str], context_limit=0) -> dict:
        report = {"provider": "soccersapi", "seasons": [], "context_saved": 0}
        for season in season_ids:
            payload = self.season(season)
            frame = normalize_soccers(payload)
            if frame.empty:
                report["seasons"].append({"season": season, "matches": 0})
                continue
            self.store.upsert(frame)
            report["seasons"].append(
                {
                    "season": season,
                    "matches": len(frame),
                    "stats_pairs": int(frame.home_corners.notna().sum()),
                    "plan": payload.get("meta", {}).get("plan"),
                }
            )
        # Contexto de futuros partidos, nunca reconstruido con información de después.
        all_matches = self.store.matches()
        future = all_matches.loc[
            (all_matches.source == "soccersapi")
            & all_matches.status.eq("SCHEDULED")
            & (all_matches.date > pd.Timestamp.now(tz="UTC"))
        ].head(context_limit)
        for match in future.to_dict("records"):
            sid = str(match["external_id"])
            injuries = self.http.get("/fixtures/", {"t": "match_sidelined", "id": sid}, ttl=21600)
            odds = self.http.get(
                "/fixtures/", {"t": "match_odds", "id": sid, "odds_format": "decimal"}, ttl=21600
            )
            self.store.snapshot(match["id"], "injuries", injuries)
            self.store.snapshot(match["id"], "prematch", normalized_context(injuries, odds))
            report["context_saved"] += 1
        return report

    def close(self):
        self.http.close()


class FootballData:
    def __init__(self, store: Store, transport=None):
        self.store = store
        self.http = HTTP(
            store,
            "football-data.org",
            "https://api.football-data.org/v4",
            {"X-Auth-Token": credential("FOOTBALL_DATA_TOKEN")},
            budget=500,
            interval=6.2,
            transport=transport,
        )

    def sync(self, competition="CL", season: int | None = None):
        if not re.fullmatch(r"[A-Z0-9]{2,6}", competition):
            raise ValueError("Código de competición inválido.")
        payload = self.http.get(
            f"/competitions/{competition}/matches", {"season": season} if season else {}, ttl=21600
        )
        frame = normalize_football_data(payload)
        if not frame.empty:
            self.store.upsert(frame)
        return {"provider": "football-data.org", "competition": competition, "matches": len(frame)}

    def close(self):
        self.http.close()


def coverage_report(matches: pd.DataFrame) -> dict:
    finished = matches.loc[matches.status.eq("FINISHED")]
    return {
        "matches": len(matches),
        "finished": len(finished),
        "last_result": str(finished.date.max()) if len(finished) else None,
        "sources": matches.source.value_counts().to_dict() if len(matches) else {},
        "observed_values": {c: int(finished[c].notna().sum()) for c in STAT_COLUMNS},
    }
