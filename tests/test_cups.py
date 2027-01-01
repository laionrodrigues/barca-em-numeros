import numpy as np
import pytest

from barca.cups import simulate_knockout

FLAT = {"attack": 0.0, "defence": 0.0}


def _params(**overrides):
    teams = {n: dict(FLAT) for n in "ABCDEFGH"}
    teams.update(overrides)
    return {"mu": 0.2, "home_adv": 0.25, "default_team": {"attack": -0.5, "defence": -0.5}, "teams": teams}


def _tie(home, away, legs=1, neutral=True, winner=None):
    return {"home": home, "away": away, "legs": legs, "neutral": neutral, "winner": winner}


SUPERCOPA = {"draw": "fixed", "current_round": [_tie("A", "B"), _tie("C", "D")],
             "later_rounds": [{"legs": 1, "neutral": True}]}
EIGHT = {"current_round": [_tie("A", "B", neutral=False), _tie("C", "D", neutral=False),
                           _tie("E", "F", neutral=False), _tie("G", "H", neutral=False)],
         "later_rounds": [{"legs": 1, "neutral": False, "host": "lower_division"}, {"legs": 1, "neutral": True}]}


def test_strong_team_usually_wins():
    p = simulate_knockout(SUPERCOPA, _params(A={"attack": 2.0, "defence": 0.0}), n_sims=2000)
    assert p["A"] > 0.9


@pytest.mark.parametrize("draw", ["fixed", "random"])
def test_probs_sum_to_one(draw):
    p = simulate_knockout({**EIGHT, "draw": draw}, _params(), n_sims=2000)
    assert sum(p.values()) == pytest.approx(1.0)
    assert set(p) <= set("ABCDEFGH")


def test_decided_tie_winner_advances():
    cup = {**SUPERCOPA, "current_round": [_tie("A", "B", winner="B"), _tie("C", "D")]}
    p = simulate_knockout(cup, _params(A={"attack": 3.0, "defence": 0.0}), n_sims=1000)
    assert p.get("A", 0.0) == 0.0
    assert p["B"] > 0


def test_two_leg_equal_teams_near_half():
    cup = {"draw": "fixed", "current_round": [_tie("A", "B", legs=2, neutral=False)], "later_rounds": []}
    p = simulate_knockout(cup, _params(), n_sims=4000)
    assert p["A"] == pytest.approx(0.5, abs=0.03)


def test_knockout_odds_per_tie():
    from barca.cups import knockout_odds
    cup = {**SUPERCOPA, "current_round": [_tie("A", "B", winner="B"), _tie("C", "D")]}
    res = knockout_odds(cup, _params(C={"attack": 2.0, "defence": 0.0}), n_sims=1000)
    t0, t1 = res["ties"]
    assert (t0["home"], t0["away"], t0["p_home"]) == ("A", "B", 0.0)
    assert t1["p_home"] > 0.8
    assert sum(r["p_win"] for r in res["teams"]) == pytest.approx(1.0)
    assert {r["name"] for r in res["teams"]} == {"B", "C", "D"}


def test_lower_division_side_hosts_and_top_flight_pairs_keep_the_draw():
    from barca.cups import _host_first
    rnd = {"legs": 1, "neutral": False, "host": "lower_division"}
    params = _params(A={"attack": 1.0, "defence": 1.0}, B={"attack": -1.0, "defence": -1.0})
    lower = {"Z"}
    assert _host_first(params, "A", "Z", rnd, lower) == ("Z", "A")
    assert _host_first(params, "Z", "A", rnd, lower) == ("Z", "A")
    assert _host_first(params, "A", "B", rnd, lower) == ("A", "B")  # stronger side drawn first keeps home
    assert _host_first(params, "B", "A", rnd, lower) == ("B", "A")


def _leg(home, away, goals=None, shootout=None):
    return {"home": home, "away": away, "goals": goals, "shootout": shootout}


def test_tie_from_legs():
    from barca.cups import tie_from_legs
    assert tie_from_legs([_leg("A", "B", (2, 0)), _leg("B", "A", (3, 0))], 2)["winner"] == "B"
    level = tie_from_legs([_leg("A", "B", (1, 0)), _leg("B", "A", (1, 0), shootout="away")], 2)
    assert level["winner"] == "A"
    half = tie_from_legs([_leg("A", "B", (2, 1)), _leg("B", "A")], 2)
    assert (half["home"], half["winner"], half["first_leg"]) == ("A", None, [2, 1])
    assert tie_from_legs([_leg("A", "B")], 1) == {"home": "A", "away": "B", "legs": 1, "neutral": False, "winner": None}


def test_first_leg_lead_carries_into_the_second_leg():
    cup = {"current_round": [{**_tie("A", "B", legs=2, neutral=False), "first_leg": [6, 0]}], "later_rounds": []}
    assert simulate_knockout(cup, _params(), 2000)["A"] > 0.99


def test_level_ties_go_to_extra_time_before_penalties():
    from barca.cups import play_tie
    from barca.poisson import expected_goals, outcome_probs
    params = _params(A={"attack": 0.6, "defence": 0.4})
    win, draw, _ = outcome_probs(*expected_goals(params, "A", "B", True))
    et_win, et_draw, _ = outcome_probs(*(x / 3 for x in expected_goals(params, "A", "B", True)))
    exact = win + draw * (et_win + et_draw / 2)
    rng = np.random.default_rng(0)
    sims = [play_tie(params, "A", "B", 1, True, rng) == "A" for _ in range(40_000)]
    assert np.mean(sims) == pytest.approx(exact, abs=0.01)
