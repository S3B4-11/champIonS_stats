"""Estudio aislado. No guarda ni sustituye modelos de producción y no consulta APIs.

Compara variantes predefinidas en ventanas temporales y una prueba final común.
La evidencia de la muestra CC0 no se atribuye a la base privada del propietario.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict, deque
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, PoissonRegressor
from sklearn.metrics import accuracy_score, log_loss, mean_poisson_deviance
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from champions.features import prepare_features
from champions.model import RollingBaseline, paired
from champions.probability import fit_rho, markets, score_matrix
from champions.schema import normalize_matches

VARIANTS = ("actual", "cara_a_cara", "recencia_365", "clasificador_1x2", "mezcla_50_50")


def head_to_head(matches: pd.DataFrame) -> pd.DataFrame:
    history = defaultdict(lambda: deque(maxlen=5))
    rows = []
    finished = matches.loc[matches.status.eq("FINISHED")].sort_values(["date", "id"])
    for _, day in finished.groupby(finished.date.dt.floor("D"), sort=True):
        for m in day.to_dict("records"):
            pair = tuple(sorted((m["home"], m["away"])))
            past = [r for r in history[pair] if (m["date"] - r["date"]).days <= 1095]
            for side in ("home", "away"):
                team = m[side]
                values, weights = [], []
                for r in past:
                    gf = r["home_goals"] if team == r["home"] else r["away_goals"]
                    ga = r["away_goals"] if team == r["home"] else r["home_goals"]
                    values.append([gf, ga, 3 if gf > ga else 1 if gf == ga else 0])
                    weights.append(np.exp2(-(m["date"] - r["date"]).days / 365))
                result = np.average(values, axis=0, weights=weights) if past else [np.nan] * 3
                rows.append(
                    {
                        "id": m["id"],
                        "side": side,
                        "f_h2h_n": len(past),
                        "f_h2h_goals_for": result[0],
                        "f_h2h_goals_against": result[1],
                        "f_h2h_points": result[2],
                        "f_h2h_days": (m["date"] - past[-1]["date"]).days if past else np.nan,
                    }
                )
        # Todos los partidos de ese día se incorporan después de crear sus variables.
        for m in day.to_dict("records"):
            history[tuple(sorted((m["home"], m["away"])))].append(m)
    return pd.DataFrame(rows)


def probabilities(means, rho):
    return np.array(
        [
            [p["home"], p["draw"], p["away"]]
            for p in (markets(score_matrix(float(h), float(a), rho)) for h, a in means)
        ]
    )


def target(frame):
    truth, ids, _ = paired(frame, frame.goals)
    labels = np.where(truth[:, 0] > truth[:, 1], 0, np.where(truth[:, 0] == truth[:, 1], 1, 2))
    return truth, labels, ids


def goal_regression(training, validation, test, half_life=730):
    columns = [c for c in training if c.startswith("f_") and training[c].notna().any()]
    # Este estudio exportable no reconstruye bajas/cuotas históricas ausentes.
    columns = [c for c in columns if "absences" not in c and "market" not in c]
    weights = np.exp2(-(training.date.max() - training.date).dt.total_seconds() / 86400 / half_life)
    models = {
        "rolling_baseline": RollingBaseline("goals"),
        "poisson_regression": make_pipeline(
            SimpleImputer(strategy="median", add_indicator=True),
            StandardScaler(),
            PoissonRegressor(alpha=1, max_iter=1000),
        ),
        "hist_gradient_boosting": HistGradientBoostingRegressor(
            loss="poisson",
            max_iter=150,
            max_leaf_nodes=15,
            min_samples_leaf=25,
            learning_rate=0.05,
            l2_regularization=5,
            early_stopping=False,
            random_state=42,
        ),
    }
    losses = {}
    for name, model in models.items():
        kw = (
            {"poissonregressor__sample_weight": weights}
            if name == "poisson_regression"
            else {"sample_weight": weights}
        )
        model.fit(training[columns], training.goals, **kw)
        pred = np.clip(model.predict(validation[columns]), 0.01, 12)
        losses[name] = mean_poisson_deviance(validation.goals, pred)
    name = min(losses, key=losses.get)
    fitted = models[name]
    vy, _, _ = paired(validation, validation.goals)
    vp, _, _ = paired(validation, np.clip(fitted.predict(validation[columns]), 0.01, 12))
    tp, _, _ = paired(test, np.clip(fitted.predict(test[columns]), 0.01, 12))
    rho = fit_rho(vy, vp)
    return probabilities(vp, rho), probabilities(tp, rho), name


def wide(frame, columns):
    matrix = frame.pivot(index="id", columns="side", values=columns).sort_index()
    matrix.columns = [f"{name}_{side}" for name, side in matrix.columns]
    return matrix


def classifier(training, validation, test):
    columns = [
        c
        for c in training
        if c.startswith("f_")
        and training[c].notna().any()
        and "absences" not in c
        and "market" not in c
    ]
    x, vx, tx = [wide(f, columns) for f in (training, validation, test)]
    _, y, _ = target(training)
    _, vy, _ = target(validation)
    weights = np.exp2(
        -(
            training.groupby("id").date.first().sort_index().max()
            - training.groupby("id").date.first().sort_index()
        ).dt.total_seconds()
        / 86400
        / 730
    )
    selected = None
    best = float("inf")
    # C se elige únicamente con validación, nunca con la prueba.
    for regularization in (0.1, 1.0):
        fitted = make_pipeline(
            SimpleImputer(strategy="median", add_indicator=True),
            StandardScaler(),
            LogisticRegression(C=regularization, max_iter=2000),
        )
        fitted.fit(x, y, logisticregression__sample_weight=weights)
        p = fitted.predict_proba(vx)
        loss = log_loss(vy, p, labels=[0, 1, 2])
        if loss < best:
            best, selected = loss, fitted
    return selected.predict_proba(vx), selected.predict_proba(tx)


def scores(labels, p):
    return {
        "n": len(labels),
        "accuracy": float(accuracy_score(labels, p.argmax(1))),
        "log_loss": float(log_loss(labels, p, labels=[0, 1, 2])),
    }


def block_interval(records, variant, repeats=2000):
    """Remuestreo pareado por día UTC, conservando los partidos del mismo día juntos."""
    frame = pd.DataFrame(records)
    frame["base"] = frame.actual_correct.astype(int)
    frame["delta"] = frame[f"{variant}_correct"].astype(int) - frame.base
    days = frame.groupby("date").agg(delta=("delta", "sum"), n=("base", "size"))
    rng = np.random.default_rng(42)
    draw = rng.integers(0, len(days), size=(repeats, len(days)))
    differences = days.delta.to_numpy()[draw].sum(1) / days.n.to_numpy()[draw].sum(1)
    return [float(x) for x in np.quantile(differences, [0.025, 0.975])]


@threadpool_limits.wrap(limits=2)
def compare(matches: pd.DataFrame):
    rows = prepare_features(matches)
    enhanced = rows.merge(
        head_to_head(matches), on=["id", "side"], how="left", validate="one_to_one"
    )
    dates = rows.loc[rows.competition.eq("CL"), "date"].dt.floor("D").sort_values().unique()
    if len(dates) < 60:
        raise ValueError("Faltan fechas diferentes para una comparación temporal.")
    # Tres pruebas consecutivas disjuntas, reservando el último 20 % para una lectura final.
    splits = [(0.4, 0.5, 0.6), (0.5, 0.6, 0.7), (0.6, 0.7, 0.8), (0.6, 0.8, 1.0)]
    folds, all_records, heldout_records = [], [], []
    for index, (a, b, c) in enumerate(splits):
        val_date, test_date = (
            pd.Timestamp(dates[int(len(dates) * a)]),
            pd.Timestamp(dates[int(len(dates) * b)]),
        )
        stop = pd.Timestamp(dates[int(len(dates) * c)]) if c < 1 else None

        def split(source, val_date=val_date, test_date=test_date, stop=stop):
            tr = source.loc[source.date < val_date]
            va = source.loc[
                (source.date >= val_date) & (source.date < test_date) & source.competition.eq("CL")
            ]
            te = source.loc[(source.date >= test_date) & source.competition.eq("CL")]
            if stop is not None:
                te = te.loc[te.date < stop]
            return tr, va, te

        training, validation, test = split(rows)
        if min(training.id.nunique(), validation.id.nunique(), test.id.nunique()) < 20:
            raise ValueError("Alguna ventana temporal tiene menos de 20 partidos.")
        _, labels, ids = target(test)
        base_v, base_t, chosen = goal_regression(training, validation, test)
        _, h2h_t, h2h_name = goal_regression(*split(enhanced))
        _, recent_t, recent_name = goal_regression(training, validation, test, half_life=365)
        _, logit_t = classifier(training, validation, test)
        variants = dict(
            actual=base_t,
            cara_a_cara=h2h_t,
            recencia_365=recent_t,
            clasificador_1x2=logit_t,
            mezcla_50_50=0.5 * base_t + 0.5 * logit_t,
        )
        results = {name: scores(labels, p) for name, p in variants.items()}
        folds.append(
            {
                "kind": "holdout" if index == 3 else "rolling",
                "validation_start": str(val_date),
                "test_start": str(test_date),
                "stop_before": str(stop) if stop else None,
                "models": {"actual": chosen, "cara_a_cara": h2h_name, "recencia_365": recent_name},
                "metrics": results,
            }
        )
        metadata = test.loc[test.side.eq("home")].set_index("id")
        records = []
        for i, mid in enumerate(ids):
            record = {"id": str(mid), "date": str(metadata.loc[mid, "date"].date())}
            for name, p in variants.items():
                record[f"{name}_correct"] = bool(p[i].argmax() == labels[i])
            records.append(record)
        (heldout_records if index == 3 else all_records).extend(records)
    conclusions = {}
    for variant in VARIANTS[1:]:
        ci = block_interval(all_records, variant)
        wins = sum(
            f["metrics"][variant]["accuracy"] > f["metrics"]["actual"]["accuracy"]
            for f in folds[:3]
        )
        last = folds[-1]["metrics"]
        improvement = last[variant]["accuracy"] - last["actual"]["accuracy"]
        criteria = (
            wins >= 2
            and ci[0] > 0
            and improvement > 0
            and (last[variant]["log_loss"] <= last["actual"]["log_loss"])
        )
        conclusions[variant] = {
            "rolling_windows_won": wins,
            "rolling_delta_95_ci_by_day": ci,
            "holdout_delta_accuracy": improvement,
            "holdout_delta_95_ci_by_day": block_interval(heldout_records, variant),
            "evidence_gate_passed": bool(criteria),
            "activated": False,
        }
    return {
        "protocol": "Variantes predefinidas; validación interna, 3 ventanas y holdout; sin activar modelos.",
        "n_finished": int(matches.status.eq("FINISHED").sum()),
        "folds": folds,
        "conclusions": conclusions,
        "scope": "Solo el conjunto leído. No se atribuye esta precisión a otro dataset.",
        "caution": "La comparación final de alternativas es retrospectiva; requiere confirmación futura.",
        "production_model_modified": False,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="data/sample_champions.csv")
    parser.add_argument("--output", default="reports/local/accuracy_study.json")
    args = parser.parse_args()
    artifact = Path("artifacts/model.joblib")
    before = hashlib.sha256(artifact.read_bytes()).hexdigest() if artifact.exists() else None
    result = compare(normalize_matches(pd.read_csv(args.data)))
    after = hashlib.sha256(artifact.read_bytes()).hexdigest() if artifact.exists() else None
    if before != after:
        raise RuntimeError("El artefacto cambió durante la comparación; revisa otros procesos.")
    result["dataset_sha256"] = hashlib.sha256(Path(args.data).read_bytes()).hexdigest()
    result["production_artifact_unchanged"] = before == after
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
