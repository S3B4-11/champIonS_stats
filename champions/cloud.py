"""Actualización de servidor activada por el propietario; sin controles públicos."""

from __future__ import annotations

import json
import time
from argparse import Namespace

from champions.cli import sync, sync_has_data
from champions.config import CredentialError, cloud_sync_enabled, credential
from champions.storage import Store

SYNC_INTERVAL = 12 * 3600
RETRY_INTERVAL = 3600
PROVIDERS = {"soccersapi", "football-data.org"}
SAFE_CODES = {
    "competition_not_allowed",
    "endpoint_not_allowed",
    "include_not_allowed",
    "missing_value",
    "placeholder",
    "whitespace",
    "unreadable_file",
}


def sync_cloud(store: Store, *, clock=time.time) -> dict:
    if not cloud_sync_enabled():
        return {"state": "disabled", "attempted": False}
    configured = []
    for name in ("SOCCERS_API_KEY", "FOOTBALL_DATA_TOKEN"):
        try:
            credential(name)
            configured.append(name)
        except CredentialError:
            pass
    if not configured:
        return {"state": "missing_credentials", "attempted": False}
    now = clock()
    # Reserva transaccional compartida por visitantes, hilos y procesos de esta base.
    with store.connect() as con:
        con.execute("CREATE TABLE IF NOT EXISTS cloud_state (id INTEGER PRIMARY KEY, payload TEXT)")
        con.execute("BEGIN IMMEDIATE")
        row = con.execute("SELECT payload FROM cloud_state WHERE id=1").fetchone()
        previous = json.loads(row[0]) if row else {}
        if now < previous.get("next_attempt", 0):
            return {**previous, "attempted": False}
        pending = {"state": "updating", "attempted_at": now, "next_attempt": now + RETRY_INTERVAL}
        con.execute("INSERT OR REPLACE INTO cloud_state VALUES (1, ?)", (json.dumps(pending),))
    args = Namespace(
        provider="both",
        season_ids=None,
        history_seasons=5,
        context_matches=5,
        competitions="CL,PL,PD,BL1,SA,FL1,PPL,DED",
        season=None,
    )
    try:
        reports = sync(store, args)
        success = sync_has_data(reports)
        # Nunca persistir ni mostrar mensajes arbitrarios o respuestas de proveedor.
        providers = sorted(
            {r.get("provider") for r in reports if r.get("ok") and r.get("provider") in PROVIDERS}
        )
        errors = sorted(
            {
                r.get("reason_code") if r.get("reason_code") in SAFE_CODES else "access_or_quota"
                for r in reports
                if not r.get("ok")
            }
        )
        state = "partial" if success and errors else "ready" if success else "failed"
    except Exception:
        # Excepciones inesperadas tampoco deben reflejar cabeceras o valores privados.
        state, providers, errors = "failed", [], ["unexpected_error"]
    result = dict(
        state=state,
        attempted_at=now,
        next_attempt=clock() + (SYNC_INTERVAL if state in {"ready", "partial"} else RETRY_INTERVAL),
        providers=providers,
        errors=errors,
    )
    with store.connect() as con:
        con.execute("INSERT OR REPLACE INTO cloud_state VALUES (1, ?)", (json.dumps(result),))
    return {**result, "attempted": True}
