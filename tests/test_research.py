import pandas as pd
import pytest

from research.compare_accuracy import block_interval, head_to_head
from research.compare_counts import head_to_head_counts


def test_head_to_head_only_updates_after_the_day_and_reverses_perspective(history):
    small = history.head(3).copy()
    small.loc[small.index[1], ["home", "away", "date"]] = ["beta", "alpha", small.iloc[0].date]
    small.loc[small.index[2], ["home", "away"]] = ["alpha", "beta"]
    first = head_to_head(small)
    assert first.loc[first.id.isin(small.id.head(2)), "f_h2h_n"].eq(0).all()
    last = first.loc[first.id.eq(small.iloc[2].id)].set_index("side")
    assert last.loc["home", "f_h2h_n"] == 2
    assert last.loc["home", "f_h2h_goals_for"] == last.loc["away", "f_h2h_goals_against"]
    changed = small.copy()
    changed.loc[changed.index[2], "home_goals"] = 99
    pd.testing.assert_frame_equal(first, head_to_head(changed))


def test_head_to_head_discards_old_matches(history):
    small = history.head(2).copy()
    small.loc[small.index[1], ["home", "away"]] = [small.iloc[0].home, small.iloc[0].away]
    small.loc[small.index[1], "date"] = small.iloc[0].date + pd.Timedelta(days=1200)
    result = head_to_head(small)
    assert result.loc[result.id.eq(small.iloc[1].id), "f_h2h_n"].eq(0).all()


def test_block_comparison_is_paired_by_date():
    records = [
        {"date": "2024-01-01", "actual_correct": False, "candidate_correct": True},
        {"date": "2024-01-01", "actual_correct": False, "candidate_correct": True},
    ]
    assert block_interval(records, "candidate", repeats=100) == pytest.approx([1, 1])


def test_count_h2h_ignores_missing_statistics_and_the_current_day(history):
    sample = history.head(3).copy()
    sample.loc[:, "home"] = "alpha"
    sample.loc[:, "away"] = "beta"
    sample.loc[sample.index[1], "date"] = sample.iloc[0].date
    sample.loc[sample.index[0], ["home_corners", "away_corners"]] = [8, 2]
    sample.loc[sample.index[1], "home_corners"] = float("nan")
    features = head_to_head_counts(sample, "corners")
    assert features.loc[features.id.isin(sample.id.head(2)), "f_h2h_count"].eq(0).all()
    last = features.loc[features.id.eq(sample.iloc[2].id)].set_index("side")
    assert last.loc["home", "f_h2h_count"] == 1
    assert last.loc["home", "f_h2h_for"] == 8
    assert last.loc["away", "f_h2h_for"] == 2
    changed = sample.copy()
    changed.loc[changed.index[2], "home_corners"] = 99
    pd.testing.assert_frame_equal(features, head_to_head_counts(changed, "corners"))


def test_refresh_forecast_does_not_use_test_outcomes(history):
    from champions.features import prepare_features
    from champions.model import chronological_split
    from research.compare_refresh import forecast

    rows = prepare_features(history)
    validation_start, test_start = chronological_split(rows)
    training = rows.loc[rows.date.lt(validation_start)]
    validation = rows.loc[rows.date.ge(validation_start) & rows.date.lt(test_start)]
    test = rows.loc[rows.date.ge(test_start)]
    original = forecast(training, validation, test, "goals")
    altered = test.copy()
    altered["goals"] = 99
    pd.testing.assert_frame_equal(original, forecast(training, validation, altered, "goals"))
