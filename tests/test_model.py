import math
from datetime import date, datetime, timezone

import numpy as np
import pytest

from barca.footballdata import Match
from barca.model import fit, holdout_logloss
from tests.synth import LALIGA_NAMES, synth_matches

REF = date(2026, 12, 21)


def _corr(true, fitted, key):
    names = list(true["teams"])
    return np.corrcoef([true["teams"][n][key] for n in names], [fitted["teams"][n][key] for n in names])[0, 1]


def test_recovers_team_order():
    matches, true = synth_matches(LALIGA_NAMES, rounds=4)
    params = fit(matches, REF)
    assert _corr(true, params, "attack") > 0.8
    assert _corr(true, params, "defence") > 0.8


def test_home_advantage_positive():
    params = fit(synth_matches(LALIGA_NAMES, rounds=4)[0], REF)
    assert 0.1 < params["home_adv"] < 0.4


def test_ridge_shrinks_sparse_team():
    matches, _ = synth_matches(LALIGA_NAMES, rounds=4)
    matches.append(Match(datetime(2026, 12, 1, tzinfo=timezone.utc), "PD", "REGULAR_SEASON", 1,
                         "Newcomer", "Sevilla FC", 5, 0))
    strong = fit(matches, REF, ridge=20)["teams"]["Newcomer"]["attack"]
    weak = fit(matches, REF, ridge=0.1)["teams"]["Newcomer"]["attack"]
    assert strong < weak


def test_recent_matches_weigh_more():
    old = [Match(datetime(2026, 1, d, tzinfo=timezone.utc), "PD", "", None, "X", "Y", 3, 0) for d in range(1, 11)]
    new = [Match(datetime(2026, 12, d, tzinfo=timezone.utc), "PD", "", None, "X", "Y", 0, 0) for d in range(1, 11)]
    short = fit(old + new, REF, half_life_days=30)["teams"]["X"]["attack"]
    long = fit(old + new, REF, half_life_days=10_000)["teams"]["X"]["attack"]
    assert short < long


def test_default_team_is_weak():
    params = fit(synth_matches(LALIGA_NAMES, rounds=4)[0], REF)
    attacks = [t["attack"] for t in params["teams"].values()]
    defences = [t["defence"] for t in params["teams"].values()]
    assert params["default_team"]["attack"] == pytest.approx(np.percentile(attacks, 10))
    assert params["default_team"]["defence"] == pytest.approx(np.percentile(defences, 10))


def test_ignores_unplayed():
    params = fit(synth_matches(LALIGA_NAMES, rounds=4, played_rounds=2)[0], REF)
    assert set(params["teams"]) == set(LALIGA_NAMES)


def test_holdout_beats_uniform():
    matches, _ = synth_matches(LALIGA_NAMES, rounds=6)
    assert holdout_logloss(matches, date(2026, 9, 12), half_life_days=180, ridge=5) < math.log(3)
