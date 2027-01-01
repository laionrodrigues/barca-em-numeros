from datetime import datetime, timezone

import pytest

from barca.footballdata import Match
from barca.league import simulate_league, table
from tests.synth import LALIGA_NAMES, synth_matches


def _m(home, away, hg, ag):
    return Match(datetime(2026, 9, 1, tzinfo=timezone.utc), "PD", "REGULAR_SEASON", 1, home, away, hg, ag)


def _params(matches):
    from barca.model import fit
    return fit(matches, datetime(2026, 12, 21).date())


def test_table_counts():
    t = table([_m("A", "B", 2, 1), _m("B", "C", 0, 0)])
    assert (t["A"]["points"], t["A"]["gd"], t["A"]["played"]) == (3, 1, 1)
    assert t["B"]["points"] == 1 and t["C"]["points"] == 1 and t["B"]["played"] == 2


def test_no_remaining_leader_wins():
    matches, _ = synth_matches(LALIGA_NAMES, rounds=2)
    t = table(matches)
    leader = max(t, key=lambda n: (t[n]["points"], t[n]["gd"], t[n]["gf"]))
    res = simulate_league(matches, _params(matches), n_sims=200)
    assert next(r for r in res["teams"] if r["name"] == leader)["p_title"] == 1.0


def test_probability_totals():
    matches, _ = synth_matches(LALIGA_NAMES, rounds=4, played_rounds=2)
    res = simulate_league(matches, _params(matches), n_sims=2000)
    assert sum(r["p_title"] for r in res["teams"]) == pytest.approx(1, abs=1e-9)
    assert sum(r["p_top4"] for r in res["teams"]) == pytest.approx(4, abs=1e-9)
    assert sum(r["p_relegation"] for r in res["teams"]) == pytest.approx(3, abs=1e-9)


def test_seed_reproducible():
    matches, _ = synth_matches(LALIGA_NAMES, rounds=4, played_rounds=2)
    params = _params(matches)
    assert simulate_league(matches, params, n_sims=500, seed=7) == simulate_league(matches, params, n_sims=500, seed=7)


def test_focus_points_dist():
    matches, _ = synth_matches(LALIGA_NAMES, rounds=4, played_rounds=2)
    res = simulate_league(matches, _params(matches), n_sims=1000)
    dist = res["focus"]["points_dist"]
    assert res["focus"]["team"] == "FC Barcelona"
    assert sum(dist.values()) == pytest.approx(1)
    assert min(int(k) for k in dist) >= table(matches)["FC Barcelona"]["points"]


def test_league_rows_are_in_current_standings_order():
    """A team with more points comes first even when another, with games in hand, is projected higher."""
    from barca.model import fit
    from datetime import date
    played = [_m("A", "B", 1, 0), _m("C", "A", 0, 0)]
    to_play = [_m("B", "C", None, None), _m("C", "B", None, None), _m("B", "C", None, None)]
    rows = simulate_league(played + to_play, fit(played, date(2026, 12, 21)), 300)["teams"]
    assert [r["name"] for r in rows] == ["A", "C", "B"]
    assert rows[2]["exp_points"] > rows[0]["exp_points"]
