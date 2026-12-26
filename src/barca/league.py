"""League table and Monte Carlo simulation of the rest of a league season."""

import numpy as np

from barca import BARCA
from barca.footballdata import Match
from barca.poisson import expected_goals


def table(matches: list[Match]) -> dict[str, dict]:
    """Current standings from finished matches. Teams with only unplayed matches appear with zeros."""
    t = {}
    for m in matches:
        for team in (m.home, m.away):
            t.setdefault(team, {"played": 0, "points": 0, "gd": 0, "gf": 0})
        if not m.finished:
            continue
        for team, gf, ga in ((m.home, m.home_goals, m.away_goals), (m.away, m.away_goals, m.home_goals)):
            row = t[team]
            row["played"] += 1
            row["gf"] += gf
            row["gd"] += gf - ga
            row["points"] += 3 if gf > ga else 1 if gf == ga else 0
    return t


def rank_positions(points, gd, gf, rng) -> np.ndarray:
    """0-based finishing position of each team in each simulation (arrays shaped sims x teams)."""
    # shortcut: no head-to-head tiebreak (points, goal difference, goals for, then random); add it if title races tie often
    key = points * 1e8 + (gd + 1000) * 1e4 + gf + rng.random(points.shape)
    order = np.argsort(-key, axis=1)
    pos = np.empty_like(order)
    rows = np.arange(order.shape[0])[:, None]
    pos[rows, order] = np.arange(order.shape[1])
    return pos


def play_remaining(matches, params, teams, n_sims, rng):
    """Final points, goal difference and goals for (sims x teams), starting from the current table."""
    idx = {t: i for i, t in enumerate(teams)}
    now = table(matches)
    pts = np.tile([now[t]["points"] for t in teams], (n_sims, 1)).astype(float)
    gd = np.tile([now[t]["gd"] for t in teams], (n_sims, 1)).astype(float)
    gf = np.tile([now[t]["gf"] for t in teams], (n_sims, 1)).astype(float)
    for m in matches:
        if m.finished:
            continue
        lh, la = expected_goals(params, m.home, m.away)
        hg, ag = rng.poisson(lh, n_sims), rng.poisson(la, n_sims)
        h, a = idx[m.home], idx[m.away]
        pts[:, h] += np.where(hg > ag, 3, np.where(hg == ag, 1, 0))
        pts[:, a] += np.where(ag > hg, 3, np.where(hg == ag, 1, 0))
        gd[:, h] += hg - ag
        gd[:, a] += ag - hg
        gf[:, h] += hg
        gf[:, a] += ag
    return pts, gd, gf


def simulate_league(matches: list[Match], params: dict, n_sims: int = 10_000, seed: int = 0,
                    focus_team: str = BARCA, top_spots: int = 4, relegation_spots: int = 3) -> dict:
    rng = np.random.default_rng(seed)
    now = table(matches)
    teams = sorted(now)
    pts, gd, gf = play_remaining(matches, params, teams, n_sims, rng)
    pos = rank_positions(pts, gd, gf, rng)
    rows = [{
        "name": t,
        "played": now[t]["played"],
        "points": now[t]["points"],
        "exp_points": float(pts[:, i].mean()),
        "p_title": float((pos[:, i] == 0).mean()),
        "p_top4": float((pos[:, i] < top_spots).mean()),
        "p_relegation": float((pos[:, i] >= len(teams) - relegation_spots).mean()),
    } for i, t in enumerate(teams)]
    rows.sort(key=lambda r: (-now[r["name"]]["points"], -now[r["name"]]["gd"], -now[r["name"]]["gf"]))  # current standings
    focus = None
    if focus_team in now:
        values, counts = np.unique(pts[:, teams.index(focus_team)], return_counts=True)
        focus = {"team": focus_team, "points_dist": {str(int(v)): float(c / n_sims) for v, c in zip(values, counts)}}
    return {"teams": rows, "focus": focus}
