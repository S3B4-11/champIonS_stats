"""Actualización trimestral fijada de antemano; comparación histórica sin activación.

Entrena antes de las últimas 20 fechas conocidas de CL previas al trimestre;
esas fechas son validación. Nunca consulta APIs ni guarda modelos de producción.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import mean_poisson_deviance
from threadpoolctl import threadpool_limits

from champions.features import prepare_features
from champions.model import chronological_split, intervals, paired, radii
from champions.probability import fit_rho
from champions.schema import TARGETS, normalize_matches
from research.compare_accuracy import block_interval, probabilities, scores
from research.compare_counts import block_improvement, fit_candidates


def forecast(training, validation, test, target):
    models, columns, losses = fit_candidates(training, validation, target)
    name = min(losses, key=lambda n: losses[n]["deviance"])
    model = models[name]
    maximum = 12 if target == "goals" else 100
    vy, _, _ = paired(validation, validation[target])
    vp, _, _ = paired(validation, np.clip(model.predict(validation[columns]), 0.01, maximum))
    tp, ids, _ = paired(test, np.clip(model.predict(test[columns]), 0.01, maximum))
    bounds = intervals(tp, radii(vy, vp))[:, 2]
    out = pd.DataFrame(
        dict(id=ids, mu_home=tp[:, 0], mu_away=tp[:, 1], low=bounds[:, 0], high=bounds[:, 1])
    ).set_index("id")
    if target == "goals":
        p = probabilities(tp, fit_rho(vy, vp))
        for i in range(3):
            out[f"p{i}"] = p[:, i]
    return out


def metrics(truth, prediction, target):
    mu = prediction[["mu_home", "mu_away"]].to_numpy()
    total = truth.sum(1)
    out = dict(
        n_matches=len(truth),
        mae_total=float(np.abs(total - mu.sum(1)).mean()),
        mae_per_team=float(np.abs(truth - mu).mean()),
        poisson_deviance=float(mean_poisson_deviance(truth.ravel(), mu.ravel())),
        interval_coverage=float(((total >= prediction.low) & (total <= prediction.high)).mean()),
        interval_width=float((prediction.high - prediction.low).mean()),
    )
    if target == "goals":
        labels = np.where(truth[:, 0] > truth[:, 1], 0, np.where(truth[:, 0] == truth[:, 1], 1, 2))
        out.update(scores(labels, prediction[["p0", "p1", "p2"]].to_numpy()))
    return out


@threadpool_limits.wrap(limits=2)
def compare(matches):
    rows = prepare_features(matches)
    validation_start, holdout_start = chronological_split(rows)
    results = dict(
        validation_start=str(validation_start), test_start=str(holdout_start), targets={}
    )
    for target in TARGETS:
        valid = rows.loc[rows[target].notna()]
        complete = valid.groupby("id").size()
        valid = valid.loc[valid.id.isin(complete[complete.eq(2)].index)]
        earlier = valid.loc[valid.competition.eq("CL") & valid.date.lt(holdout_start)]
        days = earlier.date.dt.floor("D").sort_values().unique()
        if len(days) < 40:
            results["targets"][target] = dict(skipped="Pocas fechas anteriores a la prueba final")
            continue
        cuts = [(0.4, 0.55, 0.7), (0.55, 0.7, 0.85), (0.7, 0.85, 1)]
        windows = [
            (
                pd.Timestamp(days[int(len(days) * a)]),
                pd.Timestamp(days[int(len(days) * b)]),
                pd.Timestamp(days[int(len(days) * c)]) if c < 1 else holdout_start,
            )
            for a, b, c in cuts
        ]
        if target == "goals":
            # Mismas tres ventanas que el estudio 1X2 anterior.
            all_days = (
                valid.loc[valid.competition.eq("CL")].date.dt.floor("D").sort_values().unique()
            )
            windows = [
                (
                    pd.Timestamp(all_days[int(len(all_days) * a)]),
                    pd.Timestamp(all_days[int(len(all_days) * b)]),
                    pd.Timestamp(all_days[int(len(all_days) * c)]),
                )
                for a, b, c in [(0.4, 0.5, 0.6), (0.5, 0.6, 0.7), (0.6, 0.7, 0.8)]
            ]
        windows.append((validation_start, holdout_start, None))
        first_test = min(b for _, b, _ in windows)
        cl = valid.loc[valid.competition.eq("CL")]
        quarters = sorted(
            {
                pd.Timestamp(year=d.year, month=((d.month - 1) // 3) * 3 + 1, day=1, tz="UTC")
                for d in cl.loc[cl.date.ge(first_test), "date"]
            }
        )
        forecasts = []
        for quarter in quarters:
            stop = quarter + pd.DateOffset(months=3)
            test = cl.loc[cl.date.ge(quarter) & cl.date.lt(stop)]
            prior_dates = cl.loc[cl.date.lt(quarter), "date"].dt.floor("D").sort_values().unique()
            if len(prior_dates) < 21:
                continue
            v = pd.Timestamp(prior_dates[-20])
            training = valid.loc[valid.date.lt(v)]
            validation = cl.loc[cl.date.ge(v) & cl.date.lt(quarter)]
            if training.id.nunique() < 120 or validation.id.nunique() < 20 or test.empty:
                continue
            forecasts.append(forecast(training, validation, test, target))
        if not forecasts:
            results["targets"][target] = dict(skipped="No hay historia suficiente")
            continue
        refreshed = pd.concat(forecasts)
        folds, rolling_records, final_records = [], [], []
        for i, (a, b, stop) in enumerate(windows):
            training = valid.loc[valid.date.lt(a)]
            validation = cl.loc[cl.date.ge(a) & cl.date.lt(b)]
            test = cl.loc[cl.date.ge(b)]
            if stop is not None:
                test = test.loc[test.date.lt(stop)]
            if training.id.nunique() < 120 or min(validation.id.nunique(), test.id.nunique()) < 20:
                folds.append(
                    dict(skipped="Muestra insuficiente", kind="rolling" if i < 3 else "holdout")
                )
                continue
            actual = forecast(training, validation, test, target)
            truth, ids, _ = paired(test, test[target])
            if not actual.index.isin(refreshed.index).all():
                raise ValueError(
                    f"Faltan pronósticos previos para {target}; no reducir la muestra para favorecer una variante."
                )
            revised = refreshed.loc[ids]
            folds.append(
                dict(
                    kind="rolling" if i < 3 else "holdout",
                    validation_start=str(a),
                    test_start=str(b),
                    stop_before=str(stop),
                    metrics=dict(
                        actual=metrics(truth, actual, target),
                        trimestral=metrics(truth, revised, target),
                    ),
                )
            )
            metadata = test.loc[test.side.eq("home")].set_index("id")
            new_records = []
            for j, mid in enumerate(ids):
                record = dict(date=str(metadata.loc[mid, "date"].date()))
                for name, p in [("actual", actual), ("trimestral", revised)]:
                    record[f"{name}_error"] = float(
                        abs(truth[j].sum() - p.loc[mid, ["mu_home", "mu_away"]].sum())
                    )
                    if target == "goals":
                        label = (
                            0
                            if truth[j, 0] > truth[j, 1]
                            else 1
                            if truth[j, 0] == truth[j, 1]
                            else 2
                        )
                        record[f"{name}_correct"] = bool(
                            p.loc[mid, ["p0", "p1", "p2"]].to_numpy().argmax() == label
                        )
                new_records.append(record)
            (rolling_records if i < 3 else final_records).extend(new_records)
        rolling = [f for f in folds[:3] if "metrics" in f]
        final = folds[-1].get("metrics")
        conclusion = {}
        if final and rolling_records:
            if target == "goals":
                ci = block_interval(rolling_records, "trimestral")
                wins = sum(
                    f["metrics"]["trimestral"]["accuracy"] > f["metrics"]["actual"]["accuracy"]
                    for f in rolling
                )
                delta = final["trimestral"]["accuracy"] - final["actual"]["accuracy"]
                passed = (
                    len(rolling) == 3
                    and wins >= 2
                    and ci[0] > 0
                    and delta > 0
                    and final["trimestral"]["log_loss"] <= final["actual"]["log_loss"]
                )
                conclusion = dict(
                    rolling_windows_won=wins,
                    rolling_delta_ci95=ci,
                    holdout_delta_accuracy=delta,
                    holdout_delta_ci95=block_interval(final_records, "trimestral"),
                    evidence_gate_passed=bool(passed),
                )
            else:
                ci = block_improvement(rolling_records, "trimestral")
                wins = sum(
                    f["metrics"]["trimestral"]["mae_total"] < f["metrics"]["actual"]["mae_total"]
                    for f in rolling
                )
                delta = final["actual"]["mae_total"] - final["trimestral"]["mae_total"]
                preserved = (
                    final["trimestral"]["mae_per_team"] <= final["actual"]["mae_per_team"]
                    and final["trimestral"]["poisson_deviance"]
                    <= final["actual"]["poisson_deviance"]
                )
                passed = (
                    len(rolling) == 3
                    and wins >= 2
                    and ci["lower_bonferroni"] > 0
                    and delta > 0
                    and preserved
                )
                conclusion = dict(
                    rolling_windows_won=wins,
                    rolling_mae_reduction=ci,
                    holdout_mae_reduction=delta,
                    holdout_mae_reduction_interval=block_improvement(final_records, "trimestral"),
                    quality_preserved=bool(preserved),
                    evidence_gate_passed=bool(passed),
                )
        results["targets"][target] = dict(folds=folds, conclusion=conclusion, activated=False)
        print(f"Evaluado: {target}", flush=True)
    results["protocol"] = (
        "Reajuste cada trimestre UTC; últimas 20 fechas previas de CL para validar; parámetros y selección sin futuro."
    )
    results["caution"] = (
        "Exploratorio retrospectivo; no garantiza rendimiento futuro. Sin activación automática."
    )
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True)
    parser.add_argument("--output", default="reports/local/refresh_study.json")
    args = parser.parse_args()
    p = Path(args.data)
    report = compare(normalize_matches(pd.read_csv(p)))
    report["dataset_sha256"] = hashlib.sha256(p.read_bytes()).hexdigest()
    destination = Path(args.output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )
    print("Informe guardado: " + str(destination))


if __name__ == "__main__":
    main()
