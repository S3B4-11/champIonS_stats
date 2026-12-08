"""Comparación aislada de errores de conteo; no activa ni guarda estimadores.

Protocolo fijado antes de leer resultados: cuatro variantes, tres ventanas previas
y la misma prueba final de producción. Datos e informes privados fuera de Git.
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
from sklearn.linear_model import PoissonRegressor
from sklearn.metrics import mean_absolute_error, mean_poisson_deviance
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from champions.features import prepare_features
from champions.model import (
    RollingBaseline,
    chronological_split,
    count_metrics,
    intervals,
    paired,
    radii,
)
from champions.schema import TARGETS, normalize_matches

VARIANTS = ("actual", "seleccion_mae_total", "media_movil", "recencia_365", "cara_a_cara")


def head_to_head_counts(matches, target):
    history = defaultdict(lambda: deque(maxlen=5))
    output = []
    finished = matches.loc[matches.status.eq("FINISHED")].sort_values(["date", "id"])
    for _, day in finished.groupby(finished.date.dt.floor("D"), sort=True):
        for match in day.to_dict("records"):
            pair = tuple(sorted((match["home"], match["away"])))
            past = [
                m
                for m in history[pair]
                if (match["date"] - m["date"]).days <= 1095
                and pd.notna(m[f"home_{target}"])
                and pd.notna(m[f"away_{target}"])
            ]
            for side in ("home", "away"):
                values, weights = [], []
                for m in past:
                    perspective = "home" if m["home"] == match[side] else "away"
                    other = "away" if perspective == "home" else "home"
                    values.append([m[f"{perspective}_{target}"], m[f"{other}_{target}"]])
                    weights.append(np.exp2(-(match["date"] - m["date"]).days / 365))
                means = np.average(values, axis=0, weights=weights) if past else [np.nan, np.nan]
                output.append(
                    dict(
                        id=match["id"],
                        side=side,
                        f_h2h_count=len(past),
                        f_h2h_for=means[0],
                        f_h2h_against=means[1],
                        f_h2h_days=(match["date"] - past[-1]["date"]).days if past else np.nan,
                    )
                )
        for match in day.to_dict("records"):
            history[tuple(sorted((match["home"], match["away"])))].append(match)
    return pd.DataFrame(output)


def fit_candidates(training, validation, target, half_life=730):
    columns = [
        c
        for c in training
        if c.startswith("f_")
        and training[c].notna().any()
        and "absences" not in c
        and "market" not in c
    ]
    weights = np.exp2(-(training.date.max() - training.date).dt.total_seconds() / 86400 / half_life)
    models = {"rolling_baseline": RollingBaseline(target)}
    if training[target].sum() > 0:
        models.update(
            poisson_regression=make_pipeline(
                SimpleImputer(strategy="median", add_indicator=True),
                StandardScaler(),
                PoissonRegressor(alpha=1, max_iter=1000),
            ),
            hist_gradient_boosting=HistGradientBoostingRegressor(
                loss="poisson",
                max_iter=150,
                max_leaf_nodes=15,
                min_samples_leaf=25,
                learning_rate=0.05,
                l2_regularization=5,
                early_stopping=False,
                random_state=42,
            ),
        )
    truth, _, _ = paired(validation, validation[target])
    losses = {}
    maximum = 12 if target == "goals" else 100
    for name, model in models.items():
        kw = (
            {"poissonregressor__sample_weight": weights}
            if name == "poisson_regression"
            else {"sample_weight": weights}
        )
        model.fit(training[columns], training[target], **kw)
        p = np.clip(model.predict(validation[columns]), 0.01, maximum)
        means, _, _ = paired(validation, p)
        losses[name] = dict(
            deviance=float(mean_poisson_deviance(validation[target], p)),
            mae_total=float(mean_absolute_error(truth.sum(1), means.sum(1))),
        )
    return models, columns, losses


def block_improvement(records, variant, repeats=10000):
    frame = pd.DataFrame(records)
    frame["delta"] = frame.actual_error - frame[f"{variant}_error"]
    days = frame.groupby("date").agg(delta=("delta", "sum"), n=("delta", "size"))
    draw = np.random.default_rng(42).integers(0, len(days), (repeats, len(days)))
    differences = days.delta.to_numpy()[draw].sum(1) / days.n.to_numpy()[draw].sum(1)
    # Límite unilateral conservador para 6 objetivos × 4 variantes exploratorias.
    return dict(
        ci95=[float(x) for x in np.quantile(differences, [0.025, 0.975])],
        lower_bonferroni=float(
            np.quantile(differences, 0.05 / (len(TARGETS) * (len(VARIANTS) - 1)))
        ),
    )


@threadpool_limits.wrap(limits=2)
def compare(matches):
    rows = prepare_features(matches)
    val_start, test_start = chronological_split(rows)
    report = dict(validation_start=str(val_start), test_start=str(test_start), targets={})
    for target in TARGETS:
        valid = rows.loc[rows[target].notna()]
        complete = valid.groupby("id").size()
        valid = valid.loc[valid.id.isin(complete[complete.eq(2)].index)]
        available = valid.loc[valid.competition.eq("CL") & (valid.date < test_start)]
        days = available.date.dt.floor("D").sort_values().unique()
        if len(days) < 40:
            report["targets"][target] = dict(skipped="Pocas fechas anteriores a la prueba final")
            continue
        enhanced = valid.merge(
            head_to_head_counts(matches, target), on=["id", "side"], validate="one_to_one"
        )
        cuts = [(0.4, 0.55, 0.7), (0.55, 0.7, 0.85), (0.7, 0.85, 1)]
        windows = [
            (
                pd.Timestamp(days[int(len(days) * a)]),
                pd.Timestamp(days[int(len(days) * b)]),
                pd.Timestamp(days[int(len(days) * c)]) if c < 1 else test_start,
            )
            for a, b, c in cuts
        ] + [(val_start, test_start, None)]
        folds, records, final_records = [], [], []
        for index, (a, b, stop) in enumerate(windows):

            def split(source, a=a, b=b, stop=stop):
                tr = source.loc[source.date < a]
                va = source.loc[source.date.ge(a) & source.date.lt(b) & source.competition.eq("CL")]
                te = source.loc[source.date.ge(b) & source.competition.eq("CL")]
                return tr, va, te.loc[te.date.lt(stop)] if stop is not None else te

            tr, va, te = split(valid)
            sizes = [f.id.nunique() for f in (tr, va, te)]
            if sizes[0] < 120 or min(sizes[1:]) < 20:
                folds.append(
                    dict(
                        kind="rolling" if index < 3 else "holdout",
                        skipped="Muestra insuficiente",
                        sizes=sizes,
                    )
                )
                continue
            models, columns, losses = fit_candidates(tr, va, target)
            current = min(losses, key=lambda n: losses[n]["deviance"])
            by_mae = min(losses, key=lambda n: losses[n]["mae_total"])
            recent, recent_cols, recent_losses = fit_candidates(tr, va, target, half_life=365)
            recent_name = min(recent_losses, key=lambda n: recent_losses[n]["deviance"])
            htr, hva, hte = split(enhanced)
            hmodels, hcols, hlosses = fit_candidates(htr, hva, target)
            hname = min(hlosses, key=lambda n: hlosses[n]["deviance"])
            choices = dict(
                actual=(models[current], columns, va, te, current),
                seleccion_mae_total=(models[by_mae], columns, va, te, by_mae),
                media_movil=(models["rolling_baseline"], columns, va, te, "rolling_baseline"),
                recencia_365=(recent[recent_name], recent_cols, va, te, recent_name),
                cara_a_cara=(hmodels[hname], hcols, hva, hte, hname),
            )
            truth, ids, _ = paired(te, te[target])
            metadata = te.loc[te.side.eq("home")].set_index("id")
            errors, metrics, names = {}, {}, {}
            maximum = 12 if target == "goals" else 100
            for variant, (model, cols, validation, test, name) in choices.items():
                vy, _, _ = paired(validation, validation[target])
                vp, _, _ = paired(
                    validation, np.clip(model.predict(validation[cols]), 0.01, maximum)
                )
                tp, predicted_ids, _ = paired(
                    test, np.clip(model.predict(test[cols]), 0.01, maximum)
                )
                if not np.array_equal(ids, predicted_ids):
                    raise ValueError("Las variantes no comparan los mismos partidos")
                radius = radii(vy, vp)
                metrics[variant] = count_metrics(truth, tp, radius)
                bounds = intervals(tp, radius)
                metrics[variant]["mean_total_interval_width"] = float(
                    np.diff(bounds[:, 2], axis=1).mean()
                )
                errors[variant] = np.abs(truth.sum(1) - tp.sum(1))
                names[variant] = name
            folds.append(
                dict(
                    kind="rolling" if index < 3 else "holdout",
                    validation_start=str(a),
                    test_start=str(b),
                    stop_before=str(stop),
                    sizes=sizes,
                    models=names,
                    metrics=metrics,
                )
            )
            new_records = [
                dict(
                    date=str(metadata.loc[mid, "date"].date()),
                    **{f"{v}_error": float(errors[v][i]) for v in VARIANTS},
                )
                for i, mid in enumerate(ids)
            ]
            (records if index < 3 else final_records).extend(new_records)
        rolling = [f for f in folds if f["kind"] == "rolling" and "metrics" in f]
        final = next((f for f in folds if f["kind"] == "holdout" and "metrics" in f), None)
        conclusions = {}
        if records and final_records:
            for variant in VARIANTS[1:]:
                ci = block_improvement(records, variant)
                wins = sum(
                    f["metrics"][variant]["mae_total"] < f["metrics"]["actual"]["mae_total"] - 1e-10
                    for f in rolling
                )
                last = final["metrics"]
                delta = last["actual"]["mae_total"] - last[variant]["mae_total"]
                passed = (
                    len(rolling) == 3
                    and wins >= 2
                    and ci["lower_bonferroni"] > 0
                    and delta > 1e-10
                    and last[variant]["mae_per_team"] <= last["actual"]["mae_per_team"]
                )
                conclusions[variant] = dict(
                    rolling_windows_won=wins,
                    rolling_improvement=ci,
                    holdout_mae_reduction=delta,
                    holdout_improvement=block_improvement(final_records, variant),
                    evidence_gate_passed=bool(passed),
                    activated=False,
                )
        report["targets"][target] = dict(folds=folds, conclusions=conclusions)
    report["caution"] = (
        "Exploratorio retrospectivo. No garantiza mejoras futuras. Sin activación automática."
    )
    report["production_model_modified"] = False
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True)
    parser.add_argument("--output", default="reports/local/counts_study.json")
    args = parser.parse_args()
    data = Path(args.data)
    report = compare(normalize_matches(pd.read_csv(data)))
    report["dataset_sha256"] = hashlib.sha256(data.read_bytes()).hexdigest()
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
    )
    print("Estudio guardado: " + str(path))


if __name__ == "__main__":
    main()
