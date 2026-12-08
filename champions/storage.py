"""Persistencia local, caché de API y snapshots previos al inicio."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pandas as pd

from champions.schema import STAT_COLUMNS, normalize_matches, now_utc

PRIORITY = {"openfootball": 1, "football-data.org": 2, "soccersapi": 3, "csv": 4}


class Store:
    def __init__(self, path: str | Path = "data/champions.sqlite"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as con:
            con.executescript("""
                CREATE TABLE IF NOT EXISTS matches (id TEXT PRIMARY KEY, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS external_ids (
                    source TEXT, external_id TEXT, match_id TEXT,
                    PRIMARY KEY (source, external_id));
                CREATE TABLE IF NOT EXISTS snapshots (
                    match_id TEXT, observed_at TEXT, kind TEXT, payload TEXT,
                    PRIMARY KEY (match_id, observed_at, kind));
                CREATE TABLE IF NOT EXISTS http_cache (
                    key TEXT PRIMARY KEY, stored_at TEXT, payload TEXT);
                CREATE TABLE IF NOT EXISTS requests (
                    provider TEXT, day TEXT, count INTEGER, PRIMARY KEY (provider, day));
                CREATE TABLE IF NOT EXISTS predictions (
                    match_id TEXT, created_at TEXT, model_id TEXT, payload TEXT,
                    PRIMARY KEY (match_id, created_at, model_id));
            """)

    def connect(self):
        return sqlite3.connect(self.path, timeout=30)

    def upsert(self, frame: pd.DataFrame) -> int:
        f = normalize_matches(frame)
        with self.connect() as con:
            for record in json.loads(f.to_json(orient="records", date_format="iso")):
                mid, source, eid = record["id"], record["source"], str(record["external_id"])
                # IDs estables del proveedor permiten actualizar un aplazamiento.
                mapping = (
                    con.execute(
                        "SELECT match_id FROM external_ids WHERE source=? AND external_id=?",
                        (source, eid),
                    ).fetchone()
                    if eid
                    else None
                )
                if mapping:
                    mid = record["id"] = mapping[0]
                old = con.execute("SELECT payload FROM matches WHERE id=?", (mid,)).fetchone()
                if old:
                    previous = json.loads(old[0])
                    higher = PRIORITY.get(source, 0) >= PRIORITY.get(previous["source"], 0)
                    merged = previous.copy()
                    for k, value in record.items():
                        if value is not None and (higher or previous.get(k) is None):
                            merged[k] = value
                    record = merged
                con.execute(
                    "INSERT OR REPLACE INTO matches VALUES (?, ?)",
                    (mid, json.dumps(record, ensure_ascii=False, allow_nan=False)),
                )
                if eid:
                    con.execute(
                        "INSERT OR REPLACE INTO external_ids VALUES (?, ?, ?)", (source, eid, mid)
                    )
        return len(f)

    def matches(self) -> pd.DataFrame:
        with self.connect() as con:
            records = [json.loads(x[0]) for x in con.execute("SELECT payload FROM matches")]
        if not records:
            return pd.DataFrame(
                columns=[
                    "id",
                    "date",
                    "home",
                    "away",
                    "status",
                    "competition",
                    "source",
                    *STAT_COLUMNS,
                ]
            )
        f = pd.DataFrame(records)
        f["date"] = pd.to_datetime(f.date, utc=True)
        return f.sort_values(["date", "id"]).reset_index(drop=True)

    def snapshot(self, mid: str, kind: str, payload: dict, observed_at: str | None = None):
        with self.connect() as con:
            con.execute(
                "INSERT OR REPLACE INTO snapshots VALUES (?, ?, ?, ?)",
                (mid, observed_at or now_utc(), kind, json.dumps(payload)),
            )

    def context(self, mid: str, before: str) -> dict:
        """Solo snapshots observados antes del corte solicitado; último de cada tipo."""
        with self.connect() as con:
            rows = con.execute(
                "SELECT kind, observed_at, payload FROM snapshots "
                "WHERE match_id=? ORDER BY observed_at",
                (mid,),
            ).fetchall()
        cutoff = pd.Timestamp(before)
        cutoff = cutoff.tz_localize("UTC") if cutoff.tzinfo is None else cutoff
        return {
            kind: {"observed_at": at, "data": json.loads(payload)}
            for kind, at, payload in rows
            if pd.Timestamp(at) < cutoff
        }

    def reserve_request(self, provider: str, budget: int):
        day = now_utc()[:10]
        with self.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            con.execute("INSERT OR IGNORE INTO requests VALUES (?, ?, 0)", (provider, day))
            count = con.execute(
                "SELECT count FROM requests WHERE provider=? AND day=?", (provider, day)
            ).fetchone()[0]
            if count >= budget:
                raise RuntimeError(f"Presupuesto diario local agotado para {provider} ({budget}).")
            con.execute(
                "UPDATE requests SET count=count+1 WHERE provider=? AND day=?", (provider, day)
            )

    def cache_get(self, key: str, ttl: int):
        with self.connect() as con:
            row = con.execute(
                "SELECT stored_at, payload FROM http_cache WHERE key=?", (key,)
            ).fetchone()
        if row and (pd.Timestamp.now(tz="UTC") - pd.Timestamp(row[0])).total_seconds() < ttl:
            return json.loads(row[1])
        return None

    def cache_put(self, key: str, payload):
        with self.connect() as con:
            con.execute(
                "INSERT OR REPLACE INTO http_cache VALUES (?, ?, ?)",
                (key, now_utc(), json.dumps(payload)),
            )

    def save_prediction(self, mid: str, model_id: str, payload: dict):
        with self.connect() as con:
            con.execute(
                "INSERT INTO predictions VALUES (?, ?, ?, ?)",
                (mid, now_utc(), model_id, json.dumps(payload, allow_nan=False)),
            )
