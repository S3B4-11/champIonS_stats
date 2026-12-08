"""Variables disponibles ANTES del partido; actualización agrupada por día UTC."""

from __future__ import annotations

from collections import defaultdict, deque

import numpy as np
import pandas as pd

from champions.schema import TARGETS


class History:
    def __init__(self):
        self.teams = defaultdict(lambda: deque(maxlen=20))
        self.elo = defaultdict(lambda: 1500.0)
        self.totals = defaultdict(list)

    def prior(self, target: str) -> float:
        values = self.totals[target]
        return float(np.mean(values[-1000:])) if values else np.nan

    @staticmethod
    def mean(records, key: str, prior: float, window: int = 10) -> float:
        values = [r[key] for r in list(records)[-window:] if pd.notna(r.get(key))]
        if not values:
            return prior
        # Contracción hacia la media histórica para equipos con poca muestra.
        if not np.isfinite(prior):
            return float(np.mean(values))
        return float((sum(values) + 3 * prior) / (len(values) + 3))

    def features(
        self,
        team: str,
        opponent: str,
        date: pd.Timestamp,
        home: bool,
        neutral: bool,
        competition: str,
        context: dict | None = None,
    ) -> dict:
        own, other = self.teams[team], self.teams[opponent]
        out = {
            "f_home": float(home and not neutral),
            "f_neutral": float(neutral),
            "f_champions": float(competition == "CL"),
            "f_elo_diff": self.elo[team] - self.elo[opponent],
            "f_own_games": len(own),
            "f_other_games": len(other),
            "f_days_since_known": min((date - own[-1]["date"]).days, 60) if own else 30,
            "f_other_days_since_known": min((date - other[-1]["date"]).days, 60) if other else 30,
            "f_points5": self.mean(own, "points", 1.3, 5),
            "f_other_points5": self.mean(other, "points", 1.3, 5),
        }
        for target in TARGETS:
            prior = self.prior(target)
            for name, records, key in [
                ("for", own, target),
                ("against", own, "against_" + target),
                ("opp_for", other, target),
                ("opp_against", other, "against_" + target),
            ]:
                out[f"f_{target}_{name}"] = self.mean(records, key, prior)
            out[f"f_{target}_known"] = sum(pd.notna(r.get(target)) for r in own)
        ctx = context or {}
        for name in ("home_absences", "away_absences", "market_home", "market_draw", "market_away"):
            out["f_" + name] = ctx.get(name, np.nan)
        if not home:
            out["f_home_absences"], out["f_away_absences"] = (
                out["f_away_absences"],
                out["f_home_absences"],
            )
            out["f_market_home"], out["f_market_away"] = (
                out["f_market_away"],
                out["f_market_home"],
            )
        return out

    def update_day(self, records: list[dict]):
        deltas = defaultdict(float)
        for match in records:
            h, a = match["home"], match["away"]
            gh, ga = match["home_goals"], match["away_goals"]
            advantage = 0 if match.get("neutral", False) else 65
            expected = 1 / (1 + 10 ** ((self.elo[a] - self.elo[h] - advantage) / 400))
            score = 1 if gh > ga else 0.5 if gh == ga else 0
            delta = 20 * (score - expected)
            deltas[h] += delta
            deltas[a] -= delta
            for side, team, other, goals, conceded in [
                ("home", h, "away", gh, ga),
                ("away", a, "home", ga, gh),
            ]:
                item = {
                    "date": match["date"],
                    "points": 3 if goals > conceded else 1 if goals == conceded else 0,
                }
                for target in TARGETS:
                    value = match.get(f"{side}_{target}", np.nan)
                    item[target] = value
                    item["against_" + target] = match.get(f"{other}_{target}", np.nan)
                    if pd.notna(value):
                        self.totals[target].append(float(value))
                self.teams[team].append(item)
        for team, delta in deltas.items():
            self.elo[team] += delta


def prepare_features(matches: pd.DataFrame, store=None) -> pd.DataFrame:
    """Dos filas por partido finalizado. Nunca utiliza el resultado de ese día."""
    finished = matches.loc[matches.status.eq("FINISHED")].sort_values(["date", "id"])
    history, rows = History(), []
    for _, day in finished.groupby(finished.date.dt.floor("D"), sort=True):
        records = day.to_dict("records")
        for match in records:
            ctx = context_for(store, match["id"], match["date"])
            for side, team, opponent in [
                ("home", match["home"], match["away"]),
                ("away", match["away"], match["home"]),
            ]:
                row = {
                    "id": match["id"],
                    "date": match["date"],
                    "side": side,
                    "competition": match["competition"],
                    "team": team,
                    "opponent": opponent,
                }
                row.update(
                    history.features(
                        team,
                        opponent,
                        match["date"],
                        side == "home",
                        match.get("neutral", False),
                        match["competition"],
                        ctx,
                    )
                )
                row.update({target: match.get(f"{side}_{target}", np.nan) for target in TARGETS})
                rows.append(row)
        history.update_day(records)
    return pd.DataFrame(rows)


def context_for(store, mid: str, date: pd.Timestamp) -> dict:
    if store is None:
        return {}
    snapshots = store.context(mid, date.isoformat())
    # Los snapshots normalizados solo se crean para datos realmente observados antes del inicio.
    snapshot = snapshots.get("prematch")
    if not snapshot:
        return {}
    age = (date - pd.Timestamp(snapshot["observed_at"])).total_seconds() / 3600
    return snapshot["data"] if 0 < age <= 48 else {}


def fixture_features(matches: pd.DataFrame, fixture: dict, store=None) -> pd.DataFrame:
    date = pd.Timestamp(fixture["date"])
    history = History()
    past = matches.loc[
        matches.status.eq("FINISHED") & (matches.date < date.floor("D"))
    ].sort_values(["date", "id"])
    for _, day in past.groupby(past.date.dt.floor("D"), sort=True):
        history.update_day(day.to_dict("records"))
    context = context_for(store, fixture["id"], date)
    return pd.DataFrame(
        [
            history.features(
                team,
                opponent,
                date,
                side == "home",
                fixture.get("neutral", False),
                fixture["competition"],
                context,
            )
            for side, team, opponent in [
                ("home", fixture["home"], fixture["away"]),
                ("away", fixture["away"], fixture["home"]),
            ]
        ]
    )
