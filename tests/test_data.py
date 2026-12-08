import numpy as np
import pandas as pd
import pytest

from champions.features import context_for, fixture_features, prepare_features
from champions.providers import normalize_football_data, normalize_soccers, parse_openfootball
from champions.schema import normalize_matches, team_key
from champions.storage import Store


def test_missing_stats_stay_missing(history):
    frame = normalize_matches(history.drop(columns=["home_corners", "away_corners"]))
    assert frame.home_corners.isna().all()


def test_same_day_results_never_enter_features(history):
    small = history.head(6).copy()
    small.loc[1, "date"] = small.loc[0, "date"]
    first = prepare_features(small)
    small.loc[0, "home_goals"] = 99
    second = prepare_features(small)
    features = [c for c in first if c.startswith("f_")]
    pd.testing.assert_frame_equal(
        first.loc[first.id.eq(small.iloc[1].id), features],
        second.loc[second.id.eq(small.iloc[1].id), features],
    )


def test_future_results_do_not_change_past_features(history):
    first = prepare_features(history)
    changed = history.copy()
    changed.loc[changed.index[-1], "home_goals"] = 99
    second = prepare_features(changed)
    pd.testing.assert_frame_equal(first.filter(regex="^f_"), second.filter(regex="^f_"))


def test_later_day_features_respond_to_previous_result(history):
    small = history.head(6).copy()
    first = prepare_features(small)
    small.loc[0, "home_goals"] = 99
    second = prepare_features(small)
    assert not first.filter(regex="^f_").equals(second.filter(regex="^f_"))


def test_negative_and_impossible_counts_rejected(history):
    bad = history.head(1).copy()
    bad["home_corners"] = -1
    with pytest.raises(ValueError):
        normalize_matches(bad)
    bad["home_corners"] = 1
    bad["home_shots_on_target"] = bad.home_shots + 1
    with pytest.raises(ValueError):
        normalize_matches(bad)


def test_parse_extra_time_uses_90_minute_score():
    text = """# Matches 1
▪ Finals, Round of 16
 Tue Mar 13 2024
 21:00 Arsenal FC (ENG) v FC Porto (POR) 4-2 pen. 1-0 a.e.t. (1-0, 1-0)
"""
    frame, report = parse_openfootball(text, "2023-24")
    assert tuple(frame[["home_goals", "away_goals"]].iloc[0]) == (1, 0)
    assert report["parsed"] == 1
    assert not frame.iloc[0].neutral


def test_verified_openfootball_correction():
    frame, _ = parse_openfootball(
        """▪ Finals, Semifinals
 Tue May 6 2025
 21:00 FC Internazionale Milano (ITA) v FC Barcelona (ESP) 4-3 (2-0)
""",
        "2024-25",
    )
    assert tuple(frame[["home_goals", "away_goals"]].iloc[0]) == (3, 3)


def test_football_data_excludes_ambiguous_overtime():
    payload = {
        "matches": [
            {
                "id": 5,
                "status": "FINISHED",
                "utcDate": "2024-04-01T20:00:00Z",
                "score": {"duration": "EXTRA_TIME", "fullTime": {"home": 3, "away": 2}},
                "homeTeam": {"name": "Alpha"},
                "awayTeam": {"name": "Beta"},
            }
        ]
    }
    assert normalize_football_data(payload).empty
    payload["matches"][0]["score"]["regularTime"] = {"home": 2, "away": 2}
    result = normalize_football_data(payload)
    assert result.iloc[0].home_goals == 2


def soccers_payload():
    return {
        "data": [
            {
                "id": 1,
                "status_name": "Finished",
                "time": {"datetime": "2024-05-01 20:00:00"},
                "league": {"id": "539"},
                "season_name": "23/24",
                "teams": {"home": {"id": 1, "name": "Alpha"}, "away": {"id": 2, "name": "Beta"}},
                "scores": {"ft_score": "1-1", "et_score": "2-1"},
                "stats": [{"team_id": 1, "corners": 10}],
            }
        ]
    }


def test_soccers_does_not_treat_120minute_stats_as_90():
    result = normalize_soccers(soccers_payload())
    assert result.iloc[0].home_goals == 1
    assert np.isnan(result.iloc[0].home_corners)


def test_same_fixture_from_two_sources_is_merged(tmp_path, history):
    store = Store(tmp_path / "test.sqlite")
    first = history.head(1).copy()
    first["source"] = "openfootball"
    store.upsert(first)
    second = first.copy()
    second["source"] = "soccersapi"
    second["home_corners"] = 9
    store.upsert(second)
    assert len(store.matches()) == 1
    assert store.matches().iloc[0].home_corners == 9
    store.upsert(first)
    assert store.matches().iloc[0].home_corners == 9


def test_snapshot_from_after_kickoff_never_used(tmp_path):
    store = Store(tmp_path / "test.sqlite")
    store.snapshot("match", "prematch", {"home_absences": 20}, "2024-01-02T21:00:00Z")
    assert context_for(store, "match", pd.Timestamp("2024-01-02T20:00:00Z")) == {}
    store.snapshot("match", "prematch", {"home_absences": 1}, "2024-01-02T19:00:00Z")
    assert context_for(store, "match", pd.Timestamp("2024-01-02T20:00:00Z"))["home_absences"] == 1


def test_stale_snapshot_is_not_a_training_feature(tmp_path):
    store = Store(tmp_path / "test.sqlite")
    store.snapshot("match", "prematch", {"home_absences": 20}, "2024-01-01T19:00:00Z")
    assert context_for(store, "match", pd.Timestamp("2024-01-10T20:00:00Z")) == {}


def test_canonical_team_names_match_sources():
    assert team_key("FC Bayern München") == team_key("Bayern Munich")
    assert team_key("FC Internazionale Milano") == team_key("Inter")
    assert team_key("Paris Saint-Germain FC") == team_key("Paris Saint-Germain")


def test_prediction_features_ignore_fixture_day(history):
    fixture = history.iloc[10].to_dict()
    first = fixture_features(history, fixture)
    changed = history.copy()
    changed.loc[changed.date >= fixture["date"], "home_goals"] = 90
    pd.testing.assert_frame_equal(first, fixture_features(changed, fixture))
