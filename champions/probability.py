"""Distribuciones de goles coherentes y métricas probabilísticas explícitas."""

from __future__ import annotations

import numpy as np
from scipy.optimize import minimize_scalar
from scipy.stats import poisson


def score_matrix(home: float, away: float, rho: float = 0) -> np.ndarray:
    if not (np.isfinite(home) and np.isfinite(away) and 0 < home <= 12 and 0 < away <= 12):
        raise ValueError("Las medias de goles deben estar en (0, 12].")
    size = max(12, int(max(poisson.ppf(1 - 1e-10, home), poisson.ppf(1 - 1e-10, away)))) + 1
    matrix = np.outer(poisson.pmf(np.arange(size), home), poisson.pmf(np.arange(size), away))
    # Corrección Dixon–Coles de resultados bajos; cotas garantizan masas no negativas.
    lower = max(-1 / home, -1 / away) + 1e-8
    upper = min(1, 1 / (home * away)) - 1e-8
    rho = float(np.clip(rho, lower, upper))
    matrix[0, 0] *= 1 - home * away * rho
    matrix[0, 1] *= 1 + home * rho
    matrix[1, 0] *= 1 + away * rho
    matrix[1, 1] *= 1 - rho
    return matrix / matrix.sum()


def markets(matrix: np.ndarray) -> dict:
    h, a = np.indices(matrix.shape)
    return {
        "home": float(matrix[h > a].sum()),
        "draw": float(np.trace(matrix)),
        "away": float(matrix[h < a].sum()),
        "over_2_5": float(matrix[h + a >= 3].sum()),
        "btts": float(matrix[(h >= 1) & (a >= 1)].sum()),
    }


def fit_rho(truth: np.ndarray, means: np.ndarray) -> float:
    def loss(rho):
        values = []
        for (gh, ga), (mh, ma) in zip(truth, means, strict=True):
            p = markets(score_matrix(float(mh), float(ma), rho))
            name = "home" if gh > ga else "draw" if gh == ga else "away"
            values.append(-np.log(max(p[name], 1e-12)))
        return np.mean(values)

    return float(minimize_scalar(loss, bounds=(-0.2, 0.2), method="bounded").x)


def result_metrics(truth: np.ndarray, means: np.ndarray, rho: float = 0) -> dict:
    probabilities = np.array(
        [
            [m["home"], m["draw"], m["away"], m["over_2_5"], m["btts"]]
            for m in (markets(score_matrix(float(h), float(a), rho)) for h, a in means)
        ]
    )
    labels = np.where(truth[:, 0] > truth[:, 1], 0, np.where(truth[:, 0] == truth[:, 1], 1, 2))
    onehot = np.eye(3)[labels]
    return {
        "n_matches": len(truth),
        "accuracy_1x2": float(np.mean(probabilities[:, :3].argmax(axis=1) == labels)),
        "log_loss_1x2": float(
            -np.log(np.maximum(probabilities[np.arange(len(labels)), labels], 1e-12)).mean()
        ),
        "brier_1x2_sum": float(np.square(probabilities[:, :3] - onehot).sum(axis=1).mean()),
        "accuracy_over_2_5": float(
            np.mean((probabilities[:, 3] >= 0.5) == (truth.sum(axis=1) >= 3))
        ),
        "accuracy_btts": float(np.mean((probabilities[:, 4] >= 0.5) == (truth.min(axis=1) >= 1))),
    }
