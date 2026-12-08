import numpy as np
import pandas as pd
import pytest

from champions.schema import normalize_matches


@pytest.fixture
def history():
    """Datos sintéticos SOLO para probar código; nunca para reportar precisión deportiva."""
    rng = np.random.default_rng(42)
    rows = []
    teams = ["alpha", "beta", "gamma", "delta", "epsilon", "zeta"]
    for i in range(320):
        home = teams[i % len(teams)]
        away = teams[(i + 1 + i // len(teams) % 5) % len(teams)]
        shots_h, shots_a = rng.poisson(12), rng.poisson(10)
        rows.append(
            dict(
                date=str(pd.Timestamp("2021-01-01") + pd.Timedelta(days=i)),
                home=home,
                away=away,
                competition="CL",
                status="FINISHED",
                home_goals=rng.poisson(1.7),
                away_goals=rng.poisson(1.2),
                home_corners=rng.poisson(5.5),
                away_corners=rng.poisson(4.5),
                home_yellow_cards=rng.poisson(2),
                away_yellow_cards=rng.poisson(2.3),
                home_red_cards=rng.poisson(0.08),
                away_red_cards=rng.poisson(0.1),
                home_shots=shots_h,
                away_shots=shots_a,
                home_shots_on_target=rng.binomial(shots_h, 0.35),
                away_shots_on_target=rng.binomial(shots_a, 0.3),
            )
        )
    return normalize_matches(pd.DataFrame(rows))
