"""Selección temporal por objetivo, intervalos empíricos y prueba final intacta."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import PoissonRegressor
from sklearn.metrics import mean_absolute_error, mean_poisson_deviance
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from champions.evaluation import backtest_records
from champions.features import fixture_features, prepare_features
from champions.probability import fit_rho, markets, result_metrics, score_matrix
from champions.schema import LABELS, TARGETS, now_utc


class RollingBaseline:
    def __init__(self, target: str):
        self.target = target

    def fit(self, x, y, sample_weight=None):
        self.mean = max(float(np.average(y, weights=sample_weight)), 0.01)
        return self

    def predict(self, x):
        a = x[f"f_{self.target}_for"].fillna(self.mean).to_numpy()
        b = x[f"f_{self.target}_opp_against"].fillna(self.mean).to_numpy()
        return np.maximum((a + b) / 2, 0.01)


@dataclass
class TargetModel:
    target: str
    name: str
    estimator: object
    columns: list[str]
    radius: dict
    min_team_history: int

    def predict(self, x):
        maximum = 12 if self.target == "goals" else 100
        return np.clip(self.estimator.predict(x[self.columns]), 0.01, maximum)


@dataclass
class Bundle:
    models: dict[str, TargetModel]
    report: dict
    rho: float

    def save(self, path: str | Path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, path)

    @staticmethod
    def load(path: str | Path):
        # Solo artefactos creados por este proyecto. No se aceptan archivos subidos por visitantes.
        return joblib.load(path)


def paired(frame: pd.DataFrame, values) -> tuple[np.ndarray, np.ndarray, list[str]]:
    f = frame[["id", "side"]].copy()
    f["value"] = values
    pivot = f.pivot(index="id", columns="side", values="value").dropna()
    return pivot[["home", "away"]].to_numpy(), pivot.index.to_numpy(), ["home", "away"]


def radii(truth: np.ndarray, means: np.ndarray) -> dict:
    n = len(truth)
    # Cuantil conservador del residuo absoluto en la validación; no es una garantía temporal.
    q = min(1.0, np.ceil((n + 1) * 0.8) / n)
    residuals = np.column_stack([np.abs(truth - means), np.abs(truth.sum(1) - means.sum(1))])
    values = np.quantile(residuals, q, axis=0, method="higher")
    return dict(zip(["home", "away", "total"], map(float, values), strict=True))


def intervals(means: np.ndarray, radius: dict) -> np.ndarray:
    all_means = np.column_stack([means, means.sum(axis=1)])
    r = np.array([radius[k] for k in ["home", "away", "total"]])
    return np.stack([np.maximum(0, np.floor(all_means - r)), np.ceil(all_means + r)], axis=2)


def count_metrics(truth: np.ndarray, means: np.ndarray, radius: dict) -> dict:
    bounds = intervals(means, radius)
    totals = truth.sum(axis=1)
    return {
        "n_matches": len(truth),
        "mae_per_team": float(mean_absolute_error(truth, means)),
        "mae_total": float(mean_absolute_error(totals, means.sum(1))),
        "poisson_deviance": float(mean_poisson_deviance(truth.ravel(), means.ravel())),
        "interval80_total_coverage": float(
            np.mean((totals >= bounds[:, 2, 0]) & (totals <= bounds[:, 2, 1]))
        ),
    }


def chronological_split(rows: pd.DataFrame):
    dates = rows.loc[rows.competition.eq("CL"), "date"].dt.floor("D").sort_values().unique()
    if len(dates) < 30:
        raise ValueError("Se necesitan al menos 30 fechas diferentes de Champions.")
    v, t = pd.Timestamp(dates[int(len(dates) * 0.6)]), pd.Timestamp(dates[int(len(dates) * 0.8)])
    return v, t


@threadpool_limits.wrap(limits=2)
def train(matches: pd.DataFrame, store=None, minimum_matches=120) -> Bundle:
    rows = prepare_features(matches, store)
    if rows.empty:
        raise ValueError("Carga resultados históricos antes de entrenar.")
    val_start, test_start = chronological_split(rows)
    report = {
        "created_at": now_utc(),
        "validation_start": val_start.isoformat(),
        "test_start": test_start.isoformat(),
        "last_result": matches.loc[matches.status.eq("FINISHED"), "date"].max().isoformat(),
        "fitting_policy": "Parámetros entrenados antes de validation_start; sin refit sobre prueba.",
        "features_policy": "Historial móvil actualizado solo con resultados de días anteriores.",
        "targets": {},
    }
    models, rho = {}, 0.0
    for target in TARGETS:
        valid = rows.loc[rows[target].notna()].copy()
        # Exige ambos equipos para comparar medias e intervalos por partido.
        complete = valid.groupby("id").size()
        valid = valid.loc[valid.id.isin(complete[complete.eq(2)].index)]
        train_rows = valid.loc[valid.date < val_start]
        val_rows = valid.loc[
            (valid.date >= val_start) & (valid.date < test_start) & valid.competition.eq("CL")
        ]
        test_rows = valid.loc[(valid.date >= test_start) & valid.competition.eq("CL")]
        sizes = {
            "train_matches": train_rows.id.nunique(),
            "validation_matches": val_rows.id.nunique(),
            "test_matches": test_rows.id.nunique(),
        }
        if (
            sizes["train_matches"] < minimum_matches
            or min(sizes["validation_matches"], sizes["test_matches"]) < 20
        ):
            report["targets"][target] = {
                "active": False,
                "reason": "Históricos completos insuficientes",
                **sizes,
            }
            continue
        columns = [c for c in rows if c.startswith("f_") and train_rows[c].notna().any()]
        # Bajas/cuotas solo entran tras acumular 100 partidos con snapshots previos en entrenamiento.
        for name in ["home_absences", "away_absences", "market_home", "market_draw", "market_away"]:
            c = "f_" + name
            if c in columns and train_rows.loc[train_rows[c].notna(), "id"].nunique() < 100:
                columns.remove(c)
        x, y = train_rows[columns], train_rows[target].to_numpy()
        age = (train_rows.date.max() - train_rows.date).dt.total_seconds().to_numpy() / 86400
        weights = np.exp2(-age / 730)
        candidates = {"rolling_baseline": RollingBaseline(target)}
        if np.sum(y) > 0:
            candidates["poisson_regression"] = make_pipeline(
                SimpleImputer(strategy="median", add_indicator=True),
                StandardScaler(),
                PoissonRegressor(alpha=1, max_iter=1000),
            )
            candidates["hist_gradient_boosting"] = HistGradientBoostingRegressor(
                loss="poisson",
                max_iter=150,
                max_leaf_nodes=15,
                min_samples_leaf=25,
                learning_rate=0.05,
                l2_regularization=5,
                early_stopping=False,
                random_state=42,
            )
        losses = {}
        for name, estimator in candidates.items():
            if name == "poisson_regression":
                estimator.fit(x, y, poissonregressor__sample_weight=weights)
            else:
                estimator.fit(x, y, sample_weight=weights)
            pred = np.clip(
                estimator.predict(val_rows[columns]), 0.01, 12 if target == "goals" else 100
            )
            losses[name] = float(mean_poisson_deviance(val_rows[target], pred))
        # Regla de selección fijada antes de consultar la prueba.
        best = min(losses, key=losses.get)
        estimator = candidates[best]
        model = TargetModel(target, best, estimator, columns, {}, min_team_history=3)
        vy, _, _ = paired(val_rows, val_rows[target])
        vp, _, _ = paired(val_rows, model.predict(val_rows))
        model.radius = radii(vy, vp)
        ty, test_ids, _ = paired(test_rows, test_rows[target])
        tp, _, _ = paired(test_rows, model.predict(test_rows))
        baseline = candidates["rolling_baseline"]
        bv, _, _ = paired(val_rows, np.clip(baseline.predict(val_rows[columns]), 0.01, 100))
        bt, _, _ = paired(test_rows, np.clip(baseline.predict(test_rows[columns]), 0.01, 100))
        target_report = {
            "active": True,
            "selected": best,
            **sizes,
            "validation_deviance": losses,
            "test": count_metrics(ty, tp, model.radius),
            "baseline_test": count_metrics(ty, bt, radii(vy, bv)),
            "context_features": [c for c in columns if "absences" in c or "market" in c],
        }
        if target == "goals":
            rho = fit_rho(vy, vp)
            target_report["rho"] = rho
            target_report["result_test"] = result_metrics(ty, tp, rho)
            target_report["baseline_result_test"] = result_metrics(ty, bt)
        target_report["backtest"] = backtest_records(
            test_rows,
            ty,
            tp,
            test_ids,
            intervals(tp, model.radius),
            target,
            rho if target == "goals" else 0,
        )
        report["targets"][target] = target_report
        models[target] = model
    if "goals" not in models:
        raise ValueError("No hay datos suficientes para evaluar el modelo de goles.")
    report["model_id"] = hashlib.sha256(
        (rows.to_json() + str(val_start) + "protocol-v1").encode()
    ).hexdigest()[:16]
    return Bundle(models, report, rho)


def predict(bundle: Bundle, matches: pd.DataFrame, fixture: dict, store=None) -> dict:
    date = pd.Timestamp(fixture["date"])
    if date.tzinfo is None:
        date = date.tz_localize("UTC")
        fixture = {**fixture, "date": date}
    # No simular el pasado con parámetros o calibración que aprendieron del futuro.
    if date <= pd.Timestamp(bundle.report["last_result"]):
        raise ValueError("Para partidos históricos usa el informe de prueba temporal.")
    f = fixture_features(matches, fixture, store)
    if f.f_own_games.min() < 3:
        raise ValueError("Algún equipo tiene menos de 3 partidos anteriores conocidos.")
    last = matches.loc[matches.status.eq("FINISHED") & (matches.date < date), "date"].max()
    warnings = []
    if (date - last).days > 45:
        warnings.append(
            "Historial desactualizado: actualiza las APIs antes de usar este pronóstico."
        )
    if f.f_own_games.min() < 10:
        warnings.append("Muestra reducida para uno de los equipos.")
    output = {
        "fixture": {
            k: str(v)
            for k, v in fixture.items()
            if k in ["id", "date", "home", "away", "competition"]
        },
        "created_at": now_utc(),
        "model_id": bundle.report["model_id"],
        "warnings": warnings,
        "targets": {},
        "unavailable": {},
    }
    for target in TARGETS:
        model = bundle.models.get(target)
        known = f[f"f_{target}_known"].min()
        if model is None or known < model.min_team_history:
            output["unavailable"][target] = "Datos insuficientes para este objetivo o equipo."
            continue
        values = model.predict(f)
        bounds = intervals(values[None, :], model.radius)[0]
        output["targets"][target] = {
            "label": LABELS[target],
            "model": model.name,
            "home": float(values[0]),
            "away": float(values[1]),
            "total": float(values.sum()),
            "interval80": {
                k: list(map(int, v)) for k, v in zip(["home", "away", "total"], bounds, strict=True)
            },
        }
        if target == "goals":
            matrix = score_matrix(float(values[0]), float(values[1]), bundle.rho)
            output["markets"] = markets(matrix)
            flat = np.argsort(matrix.ravel())[-5:][::-1]
            output["scorelines"] = [
                {
                    "home": int(i // len(matrix)),
                    "away": int(i % len(matrix)),
                    "probability": float(matrix.ravel()[i]),
                }
                for i in flat
            ]
    return output
