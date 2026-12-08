import pytest

from champions.evaluation import reliability_table, wilson_interval


def test_accuracy_interval_accounts_for_sample_size():
    small = wilson_interval(5, 10)
    large = wilson_interval(500, 1000)
    assert small[0] < 0.5 < small[1]
    assert large[1] - large[0] < small[1] - small[0]
    assert wilson_interval(0, 10)[0] == pytest.approx(0)
    assert wilson_interval(10, 10)[1] == pytest.approx(1)
    with pytest.raises(ValueError):
        wilson_interval(1, 0)


def test_reliability_compares_favorite_probability_with_observed_success():
    table = reliability_table(
        [{"confidence": 0.65, "correct": True}, {"confidence": 0.75, "correct": False}]
    )
    assert table.iloc[0].probabilidad_media == pytest.approx(0.7)
    assert table.iloc[0].acierto_observado == 0.5
    assert table.iloc[0].partidos == 2
