"""Synthetic fixtures: matches drawn from known team strengths, for tests and the demo page."""

from datetime import date, datetime, time, timedelta, timezone

import numpy as np

from barca.footballdata import Match
from barca.poisson import expected_goals

LALIGA_NAMES = ["FC Barcelona", "Real Madrid CF", "Real Racing Club de Santander", "CA Osasuna",
                "RCD Espanyol de Barcelona", "Málaga CF", "Deportivo Alavés", "Club Atlético de Madrid",
                "Villarreal CF", "Sevilla FC"]


def _true_params(names, rng):
    return {"mu": 0.15, "home_adv": 0.25, "default_team": {"attack": -0.5, "defence": -0.5},
            "teams": {n: {"attack": float(rng.normal(0, 0.35)), "defence": float(rng.normal(0, 0.35))} for n in names}}


def _match(params, rng, day, comp, stage, home, away, played, matchday=None):
    hg = ag = None
    if played:
        lh, la = expected_goals(params, home, away)
        hg, ag = int(rng.poisson(lh)), int(rng.poisson(la))
    when = datetime.combine(day, time(19), tzinfo=timezone.utc)
    return Match(when, comp, stage, matchday, home, away, hg, ag)


def synth_matches(names, rounds=4, played_rounds=None, seed=1, comp="PD", stage="REGULAR_SEASON",
                  start=date(2026, 8, 15)):
    """Every ordered pair once per round, rounds 7 days apart; rounds >= played_rounds are unplayed."""
    rng = np.random.default_rng(seed)
    params = _true_params(names, rng)
    played_rounds = rounds if played_rounds is None else played_rounds
    matches = [_match(params, rng, start + timedelta(days=7 * r), comp, stage, h, a, r < played_rounds, r + 1)
               for r in range(rounds) for h in names for a in names if h != a]
    return matches, params


def synth_league_phase(names, rounds=8, played_rounds=6, seed=2, start=date(2026, 9, 16)):
    """Champions League league phase: circle-method pairings, each team meets `rounds` different opponents."""
    rng = np.random.default_rng(seed)
    params = _true_params(names, rng)
    others = list(names[1:])
    matches = []
    for r in range(rounds):
        order = [names[0]] + others[r:] + others[:r]
        for i in range(len(order) // 2):
            home, away = order[i], order[-1 - i]
            if (r + i) % 2:
                home, away = away, home
            matches.append(_match(params, rng, start + timedelta(days=14 * r), "CL", "LEAGUE_STAGE",
                                  home, away, r < played_rounds, r + 1))
    return matches, params


def to_fd_payload(matches):
    """Inverse of barca.footballdata.parse_matches, in the football-data.org v4 shape."""
    return {"matches": [{
        "utcDate": m.utc_date.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "FINISHED" if m.finished else "TIMED",
        "matchday": m.matchday, "stage": m.stage,
        "homeTeam": {"name": m.home, "shortName": m.home}, "awayTeam": {"name": m.away, "shortName": m.away},
        "score": {"fullTime": {"home": m.home_goals, "away": m.away_goals}},
    } for m in matches]}


def write_demo_raw(raw_dir):
    """Synthetic La Liga + Champions League raw files and the saved Wikipedia scorers table."""
    import json
    import shutil
    from pathlib import Path
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    pd_matches, _ = synth_matches(LALIGA_NAMES, played_rounds=2)
    cl_names = ["FC Barcelona", "Real Madrid CF"] + [f"Club {i}" for i in range(3, 37)]
    cl_matches, _ = synth_league_phase(cl_names)
    for code, matches in (("PD", pd_matches), ("CL", cl_matches)):
        (raw_dir / f"{code}_2026.json").write_text(json.dumps(to_fd_payload(matches)), encoding="utf-8")
    shutil.copy(Path(__file__).parent / "fixtures" / "wiki_scorers.txt", raw_dir / "wiki_scorers.txt")
    box = "{{{{football box collapsible\n|team1=[[{}]] (1)\n|score={}\n|team2=[[{}]] (1)\n}}}}\n"
    (raw_dir / "wiki_copa_del_rey.txt").write_text("==Semi-finals==\n" + "".join(box.format(*leg) for leg in (
        ("FC Barcelona", "1–0", "Sevilla FC"), ("Sevilla FC", "", "FC Barcelona"),
        ("Real Madrid CF", "", "Villarreal CF"), ("Villarreal CF", "", "Real Madrid CF"))), encoding="utf-8")
    (raw_dir / "wiki_supercopa.txt").write_text("===Semi-finals===\n" + "".join(box.format(*leg) for leg in (
        ("FC Barcelona", "2–1", "Club Atlético de Madrid"), ("Real Madrid CF", "", "CA Osasuna"))), encoding="utf-8")
    (raw_dir / "DEMO").write_text("synthetic data from tests/synth.py; delete with the folder before a real build\n", encoding="utf-8")
