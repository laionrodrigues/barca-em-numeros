from datetime import date

import numpy as np
import pytest

from barca.champions import champions_table, playoff_ties, r16_ties
from barca.model import fit
from tests.synth import synth_league_phase

NAMES = [f"T{i}" for i in range(1, 37)]


def _setup():
    matches, _ = synth_league_phase(NAMES)
    return matches, fit(matches, date(2026, 12, 21))


def test_playoff_ties_respect_bands():
    ties = playoff_ties(NAMES, np.random.default_rng(0))
    assert len(ties) == 8
    assert set(ties[0]) & {"T9", "T10"} and set(ties[0]) & {"T23", "T24"}
    assert set(ties[7]) & {"T15", "T16"} and set(ties[7]) & {"T17", "T18"}


def test_r16_top_seeds_opposite_halves():
    rng = np.random.default_rng(0)
    winners = [a for a, _ in playoff_ties(NAMES, rng)]
    ties = r16_ties(NAMES, winners, rng)
    assert len(ties) == 8
    assert {"T1", "T2"} == ({ties[0][1], ties[7][1]})


def test_probs_sum_to_one():
    matches, params = _setup()
    assert sum(champions_table(matches, params, n_sims=300)["p_win"].values()) == pytest.approx(1.0)


def test_strongest_team_most_likely():
    matches, params = _setup()
    params["teams"]["T5"] = {"attack": 1.5, "defence": 0.5}
    p = champions_table(matches, params, n_sims=500)["p_win"]
    assert max(p, key=p.get) == "T5"


def test_champions_table_rows():
    from barca.champions import champions_table
    matches, params = _setup()
    res = champions_table(matches, params, n_sims=300)
    rows = res["teams"]
    assert len(rows) == 36
    assert sum(r["p_win"] for r in rows) == pytest.approx(1.0)
    assert sum(r["p_top8"] for r in rows) == pytest.approx(8.0)
    assert sum(r["p_top24"] for r in rows) == pytest.approx(24.0)
    assert all(r["played"] == 6 for r in rows)
    assert res["p_win"] == {r["name"]: r["p_win"] for r in rows if r["p_win"] > 0}


def test_champions_table_is_in_standings_order():
    from barca.champions import champions_table
    from barca.league import table
    matches, params = _setup()
    rows = champions_table(matches, params, n_sims=50)["teams"]
    now = table([m for m in matches if m.stage == "LEAGUE_STAGE"])
    keys = [(now[r["name"]]["points"], now[r["name"]]["gd"], now[r["name"]]["gf"]) for r in rows]
    assert keys == sorted(keys, reverse=True)


def _ko(stage, home, away, goals, day):
    from datetime import datetime, timezone
    from barca.footballdata import Match
    hg, ag = goals if goals else (None, None)
    return Match(datetime(2027, 2, day, 20, tzinfo=timezone.utc), "CL", stage, 1, home, away, hg, ag)


def test_real_knockout_results_decide_who_is_still_alive():
    from barca.champions import champions_table
    league, _ = synth_league_phase(NAMES, played_rounds=8)
    params = fit(league, date(2026, 12, 21))
    seeds = NAMES[:8]
    legs = []
    for i, seed in enumerate(seeds):  # each seed meets a playoff winner; the first four seeds lose 0-3 on aggregate
        other = NAMES[8 + i]
        legs += [_ko("LAST_16", other, seed, (2, 0) if i < 4 else (0, 0), 10),
                 _ko("LAST_16", seed, other, (0, 1) if i < 4 else None, 17)]
    res = champions_table(league + legs, params, n_sims=400)
    p_win = res["p_win"]
    assert sum(p_win.values()) == pytest.approx(1)
    assert all(p_win.get(t, 0) == 0 for t in seeds[:4] + NAMES[16:])
    assert res["stage"] == "LAST_16" and len(res["ties"]) == 8
    assert [t["p_home"] for t in res["ties"][:4]] == [1.0] * 4  # decided: the playoff winner went through
    assert all(0 < t["p_home"] < 1 and t["first_leg"] == [0, 0] for t in res["ties"][4:])
    assert all(p_win.get(t, 0) > 0 for t in NAMES[8:12] + seeds[4:])


def test_real_playoff_ties_feed_the_round_of_16():
    from barca.champions import champions_table
    league, _ = synth_league_phase(NAMES, played_rounds=8)
    params = fit(league, date(2026, 12, 21))
    from barca.league import rank_positions, play_remaining, table
    now = table(league)
    ranking = sorted(now, key=lambda t: (-now[t]["points"], -now[t]["gd"], -now[t]["gf"]))
    legs = []
    for seeded, unseeded in [(9, 24), (10, 23), (11, 22), (12, 21), (13, 20), (14, 19), (15, 18), (16, 17)]:
        a, b = ranking[unseeded - 1], ranking[seeded - 1]
        legs += [_ko("PLAYOFFS", a, b, (0, 3), 10), _ko("PLAYOFFS", b, a, (1, 0), 17)]  # seeds go through
    p_win = champions_table(league + legs, params, n_sims=400)["p_win"]
    assert all(p_win.get(t, 0) == 0 for t in ranking[16:])
    assert sum(p_win.values()) == pytest.approx(1)
