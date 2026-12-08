"""Evidencia verificable por partido y resúmenes de incertidumbre."""

import math

import numpy as np
import pandas as pd

from champions.probability import markets, score_matrix


def wilson_interval(correct: int, total: int) -> tuple[float, float]:
    """Intervalo Wilson nominal 95%; descriptivo, no garantía bajo dependencia temporal."""
    if total <= 0 or not 0 <= correct <= total:
        raise ValueError("Conteos de aciertos inválidos.")
    z = 1.959963984540054
    p = correct / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    radius = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return max(0, center - radius), min(1, center + radius)


def backtest_records(rows, truth, means, ids, bounds, target, rho=0):
    metadata = rows.loc[rows.side.eq("home")].set_index("id")
    records = []
    for mid, actual, expected, limits in zip(ids, truth, means, bounds, strict=True):
        info = metadata.loc[mid]
        item = {
            "id": str(mid),
            "date": info.date.isoformat(),
            "home": info.team,
            "away": info.opponent,
            "actual_home": int(actual[0]),
            "actual_away": int(actual[1]),
            "expected_home": float(expected[0]),
            "expected_away": float(expected[1]),
            "actual_total": int(actual.sum()),
            "expected_total": float(expected.sum()),
            "lower_total": int(limits[2, 0]),
            "upper_total": int(limits[2, 1]),
        }
        if target == "goals":
            p = markets(score_matrix(float(expected[0]), float(expected[1]), rho))
            names = ("home", "draw", "away")
            selected = names[int(np.argmax([p[k] for k in names]))]
            observed = (
                "home" if actual[0] > actual[1] else "draw" if actual[0] == actual[1] else "away"
            )
            item.update(
                prob_home=p["home"],
                prob_draw=p["draw"],
                prob_away=p["away"],
                prediction=selected,
                observed=observed,
                correct=selected == observed,
                confidence=max(p[k] for k in names),
            )
        records.append(item)
    return sorted(records, key=lambda r: (r["date"], r["id"]))


def reliability_table(records: list[dict]) -> pd.DataFrame:
    frame = pd.DataFrame(records)
    if frame.empty or "confidence" not in frame:
        return pd.DataFrame()
    frame["range"] = pd.cut(frame.confidence, [0, 0.2, 0.4, 0.6, 0.8, 1], include_lowest=True)
    return (
        frame.groupby("range", observed=True)
        .agg(
            probabilidad_media=("confidence", "mean"),
            acierto_observado=("correct", "mean"),
            partidos=("correct", "size"),
        )
        .reset_index(drop=True)
    )
