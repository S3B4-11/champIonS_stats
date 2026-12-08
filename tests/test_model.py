import json

import numpy as np
import pandas as pd
import pytest

from champions.features import prepare_features
from champions.model import chronological_split, predict, train
from champions.probability import markets, score_matrix
from champions.schema import match_id


def test_score_distribution_and_derived_probabilities():
    matrix = score_matrix(2, 1.1, -0.13)
    assert (matrix >= 0).all()
    assert matrix.sum() == pytest.approx(1)
    p = markets(matrix)
    assert p["home"] + p["draw"] + p["away"] == pytest.approx(1)
    assert 0 < p["btts"] < 1
    assert 0 < p["over_2_5"] < 1


@pytest.mark.parametrize("home,away,rho", [(12, 12, -0.2), (0.01, 0.01, 0.2), (0.02, 12, -0.2)])
def test_correlation_cannot_create_negative_probability(home, away, rho):
    m = score_matrix(home, away, rho)
    assert m.min() >= 0
    assert m.sum() == pytest.approx(1)


def test_split_keeps_teams_and_dates_together(history):
    rows = prepare_features(history)
    val, test = chronological_split(rows)
    assert rows.loc[rows.date < val].date.max() < val
    assert rows.loc[(rows.date >= val) & (rows.date < test)].date.max() < test
    assert rows.groupby("id").date.nunique().eq(1).all()


def test_full_training_reports_all_targets_and_predicts_only_future(history):
    bundle = train(history)
    assert len(bundle.models) == 6
    for target in bundle.report["targets"].values():
        assert target["active"]
        assert target["test_matches"] >= 20
        assert np.isfinite(target["test"]["mae_total"])
        records = target["backtest"]
        assert len(records) == target["test_matches"]
        assert all(
            pd.Timestamp(r["date"]) >= pd.Timestamp(bundle.report["test_start"]) for r in records
        )
        mae = np.mean([abs(r["actual_total"] - r["expected_total"]) for r in records])
        assert mae == pytest.approx(target["test"]["mae_total"])
    records = bundle.report["targets"]["goals"]["backtest"]
    accuracy = np.mean([r["correct"] for r in records])
    assert accuracy == pytest.approx(
        bundle.report["targets"]["goals"]["result_test"]["accuracy_1x2"]
    )
    future = history.date.max() + pd.Timedelta(days=7)
    fixture = {
        "id": match_id("CL", str(future), "alpha", "beta"),
        "date": future,
        "home": "alpha",
        "away": "beta",
        "competition": "CL",
    }
    result = predict(bundle, history, fixture)
    assert len(result["targets"]) == 6
    assert sum(result["markets"][k] for k in ["home", "draw", "away"]) == pytest.approx(1)
    for item in result["targets"].values():
        assert item["total"] == pytest.approx(item["home"] + item["away"])
        assert item["interval80"]["total"][0] >= 0
    json.dumps(result, allow_nan=False)
    with pytest.raises(ValueError, match="históricos"):
        predict(bundle, history, history.iloc[10].to_dict())
    with pytest.raises(ValueError, match="menos de 3"):
        predict(bundle, history, {**fixture, "home": "equipo desconocido"})


def test_missing_advanced_data_never_produces_advanced_models(history):
    columns = [c for c in history if any(k in c for k in ["corners", "cards", "shots"])]
    from champions.schema import normalize_matches

    bundle = train(normalize_matches(history.drop(columns=columns)))
    assert set(bundle.models) == {"goals"}
    assert not bundle.report["targets"]["corners"]["active"]
