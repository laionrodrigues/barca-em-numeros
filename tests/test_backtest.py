from datetime import date

import pytest

from barca.backtest import backtest
from tests.synth import LALIGA_NAMES, synth_matches


def test_backtest_beats_the_naive_guess_and_bins_add_up():
    matches, _ = synth_matches(LALIGA_NAMES, rounds=12)
    res = backtest(matches, date(2026, 9, 12))  # round 5 is played on 12 September
    assert res["n"] == 90 * 8  # rounds 5..12 are predicted, each from the rounds before it
    assert res["log_loss"] < res["baseline_log_loss"]
    assert 0 < res["accuracy"] <= 1
    assert sum(b["n"] for b in res["calibration"]) == 3 * res["n"]
    for b in res["calibration"]:
        assert 0 <= b["p"] <= 1 and 0 <= b["freq"] <= 1


def test_backtest_needs_matches_to_score():
    matches, _ = synth_matches(LALIGA_NAMES, rounds=2)
    with pytest.raises(ValueError):
        backtest(matches, date(2030, 1, 1))
