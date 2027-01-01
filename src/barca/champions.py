"""Champions League: finish the 36-team league phase, then play the knockout bracket."""

import numpy as np

from barca.cups import play_tie, simulate_knockout, tie_from_legs
from barca.footballdata import Match
from barca.league import play_remaining, rank_positions, table

LEAGUE_STAGE = "LEAGUE_STAGE"
KNOCKOUT_STAGES = ["PLAYOFFS", "LAST_16", "QUARTER_FINALS", "SEMI_FINALS", "FINAL"]

# 1-based league positions: (seeded pair, unseeded pair) for each playoff group, in bracket order
PLAYOFF_BANDS = [((9, 10), (23, 24)), ((11, 12), (21, 22)), ((13, 14), (19, 20)), ((15, 16), (17, 18))]
# playoff group index feeding each round-of-16 seed pair
R16_BANDS = {(1, 2): 3, (3, 4): 2, (5, 6): 1, (7, 8): 0}


def _pick(ranking, positions):
    return [ranking[p - 1] for p in positions]


def playoff_ties(ranking: list[str], rng) -> list[tuple[str, str]]:
    """8 two-leg ties, two per band; the better-placed team is second (hosts the return leg)."""
    ties = []
    for seeded, unseeded in PLAYOFF_BANDS:
        low = _pick(ranking, unseeded)
        rng.shuffle(low)
        ties += [(low[0], ranking[seeded[0] - 1]), (low[1], ranking[seeded[1] - 1])]
    return ties


def r16_ties(ranking: list[str], playoff_winners: list[str], rng) -> list[tuple[str, str]]:
    """8 ties in bracket order [1/2-A, 7/8-A, 5/6-A, 3/4-A, 3/4-B, 5/6-B, 7/8-B, 1/2-B]; seeds host the return leg."""
    # shortcut: approximates UEFA's bracket draw; once the real draw exists put it in cups.json["champions"]
    sides = {}
    for pair, group in R16_BANDS.items():
        seeds = _pick(ranking, pair)
        challengers = playoff_winners[2 * group: 2 * group + 2]
        rng.shuffle(seeds)
        rng.shuffle(challengers)
        sides[pair] = [(challengers[0], seeds[0]), (challengers[1], seeds[1])]
    order = [(1, 2), (7, 8), (5, 6), (3, 4)]
    return [sides[p][0] for p in order] + [sides[p][1] for p in reversed(order)]


def real_knockout(matches: list[Match]) -> tuple[str, list[dict]] | None:
    """The latest knockout stage that has fixtures, and its ties built from the legs played so far."""
    for stage in reversed(KNOCKOUT_STAGES):
        legs = sorted((m for m in matches if m.stage == stage), key=lambda m: m.utc_date)
        if legs:
            pairs: dict[frozenset, list[dict]] = {}
            for m in legs:
                goals = (m.aet or (m.home_goals, m.away_goals)) if m.finished else None
                pairs.setdefault(frozenset((m.home, m.away)), []).append(
                    {"home": m.home, "away": m.away, "goals": goals, "shootout": m.shootout})
            final = stage == "FINAL"
            return stage, [tie_from_legs(p, 1 if final else 2, final) for p in pairs.values()]
    return None


def _by_band(ties: list[dict], ranking: list[str]) -> list[dict]:
    """Real playoff ties in PLAYOFF_BANDS order, so their winners meet the right round-of-16 seeds."""
    pos = {t: i + 1 for i, t in enumerate(ranking)}
    seeded = lambda tie: min(pos[tie["home"]], pos[tie["away"]])
    return sorted(ties, key=lambda tie: next(i for i, (pair, _) in enumerate(PLAYOFF_BANDS) if seeded(tie) in pair))


def _knockout(ranking, params, rng, playoffs=None):
    ties = _by_band(playoffs, ranking) if playoffs else [{"home": a, "away": b} for a, b in playoff_ties(ranking, rng)]
    winners = [t.get("winner") or play_tie(params, t["home"], t["away"], 2, False, rng, t.get("first_leg")) for t in ties]
    alive = [play_tie(params, a, b, 2, False, rng) for a, b in r16_ties(ranking, winners, rng)]
    while len(alive) > 2:  # quarter-finals, semi-finals
        alive = [play_tie(params, alive[i], alive[i + 1], 2, False, rng) for i in range(0, len(alive), 2)]
    return play_tie(params, alive[0], alive[1], 1, True, rng)


def champions_table(matches: list[Match], params: dict, n_sims: int = 10_000, seed: int = 0) -> dict:
    """Every league-phase team: current points, P(top 8), P(top 24) and P(winning); plus the P(winning) map."""
    rng = np.random.default_rng(seed)
    league = [m for m in matches if m.stage == LEAGUE_STAGE]
    now = table(league)
    teams = sorted(now)
    # shortcut: league-phase table tiebreak is points, goal difference, goals for only
    pos = rank_positions(*play_remaining(league, params, teams, n_sims, rng), rng)
    stage, ties = real_knockout(matches) or (None, [])
    if stage in (None, "PLAYOFFS"):
        wins: dict[str, int] = {}
        for s in range(n_sims):
            champion = _knockout([teams[i] for i in np.argsort(pos[s])], params, rng, ties)
            wins[champion] = wins.get(champion, 0) + 1
        p_win = {t: n / n_sims for t, n in wins.items()}
    else:
        # shortcut: rounds after the current one are drawn at random, not UEFA's fixed bracket; upgrade if paths matter
        later = KNOCKOUT_STAGES[KNOCKOUT_STAGES.index(stage) + 1:]
        cup = {"draw": "random", "current_round": ties,
               "later_rounds": [{"legs": 1 if r == "FINAL" else 2, "neutral": r == "FINAL"} for r in later]}
        p_win = simulate_knockout(cup, params, n_sims, seed)
    rows = [{"name": t, "played": now[t]["played"], "points": now[t]["points"],
             "p_top8": float((pos[:, i] < 8).mean()), "p_top24": float((pos[:, i] < 24).mean()),
             "p_win": p_win.get(t, 0.0)} for i, t in enumerate(teams)]
    rows.sort(key=lambda r: (-now[r["name"]]["points"], -now[r["name"]]["gd"], -now[r["name"]]["gf"]))  # current standings
    tie_rows = []
    for t in ties:  # P(home side goes through) for each tie of the current stage
        final = stage == "FINAL"
        p_home = float(t["winner"] == t["home"]) if t["winner"] else sum(
            play_tie(params, t["home"], t["away"], 1 if final else 2, final, rng, t.get("first_leg")) == t["home"]
            for _ in range(n_sims)) / n_sims
        tie_rows.append({**t, "p_home": p_home})
    return {"teams": rows, "p_win": p_win, "stage": stage, "ties": tie_rows}
