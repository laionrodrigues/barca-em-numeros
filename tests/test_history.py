from datetime import date

from barca.history import as_of, backfill, upsert
from tests.synth import LALIGA_NAMES, synth_league_phase, synth_matches


def test_as_of_hides_later_results():
    matches, _ = synth_matches(LALIGA_NAMES, rounds=4)
    past = as_of(matches, date(2026, 8, 29))  # rounds 1 and 2 played by then
    assert sum(m.finished for m in past) == 2 * 90 and len(past) == len(matches)


def test_backfill_weekly_points_for_league_and_champions():
    pd, _ = synth_matches(LALIGA_NAMES, rounds=4)
    cl, _ = synth_league_phase(["FC Barcelona", "Real Madrid CF"] + [f"Club {i}" for i in range(3, 37)], played_rounds=8,
                               start=date(2026, 8, 20))
    points = backfill(pd + cl, {"PD": pd, "CL": cl}, date(2026, 8, 29), date(2026, 9, 12), n_sims=100)
    assert [p["date"] for p in points] == ["2026-08-29", "2026-09-05", "2026-09-12"]
    assert all(0 <= p["laliga"] <= 1 and 0 <= p["champions"] <= 1 and p["copa_del_rey"] is None for p in points)


def test_upsert_keeps_one_point_per_day_in_order():
    history = [{"date": "2026-12-20", "laliga": 0.9}, {"date": "2026-12-21", "laliga": 0.5}]
    out = upsert(history, {"date": "2026-12-21", "laliga": 0.6})
    out = upsert(out, {"date": "2026-12-19", "laliga": 0.8})
    assert [(p["date"], p["laliga"]) for p in out] == [("2026-12-19", 0.8), ("2026-12-20", 0.9), ("2026-12-21", 0.6)]
