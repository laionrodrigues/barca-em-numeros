"""Generic knockout simulator, used for the Copa del Rey, the Supercopa and the Champions League knockouts.

A cup (see data/cups.json) is:
  {"draw": "fixed" | "random",
   "current_round": [{"home", "away", "legs", "neutral", "winner"}],   # winner set once a tie is played
   "later_rounds": [{"legs", "neutral", "host"}],                      # host "lower_division": a lower-division side hosts
   "lower_division": [names]}                                          # optional: teams we have no data for
"""

import numpy as np

from barca.poisson import expected_goals


def play_tie(params: dict, a: str, b: str, legs: int, neutral: bool, rng, first_leg=None) -> str:
    """Winner of a tie. One leg: `a` hosts unless neutral. Two legs: `a` hosts the first; `first_leg` is its score if played.

    A level tie goes to 30 minutes of extra time (a third of a match) at the last leg's ground,
    then to penalties, treated as a coin flip.
    """
    if first_leg is None:
        lh, la = expected_goals(params, a, b, neutral)
        goals_a, goals_b = rng.poisson(lh), rng.poisson(la)
    else:
        goals_a, goals_b = first_leg
    last_host, last_guest = (b, a) if legs == 2 else (a, b)
    lh, la = expected_goals(params, last_host, last_guest, neutral)
    if legs == 2:
        goals_b, goals_a = goals_b + rng.poisson(lh), goals_a + rng.poisson(la)
    if goals_a == goals_b:
        extra_host, extra_guest = rng.poisson(lh / 3), rng.poisson(la / 3)
        if extra_host != extra_guest:
            return last_host if extra_host > extra_guest else last_guest
        return a if rng.random() < 0.5 else b
    return a if goals_a > goals_b else b


def tie_from_legs(legs: list[dict], n_legs: int, neutral: bool = False) -> dict:
    """One tie from its legs in date order, each {"home", "away", "goals": (home, away) or None, "shootout": "home"/"away"/None}.

    The winner is set once every leg is played (aggregate, then the last leg's shootout); after the
    first of two legs, `first_leg` holds its score so the simulation only plays the return leg.
    """
    a, b = legs[0]["home"], legs[0]["away"]
    tie = {"home": a, "away": b, "legs": n_legs, "neutral": neutral, "winner": None}
    played = [leg for leg in legs if leg["goals"] is not None]
    total = {a: 0, b: 0}
    for leg in played:
        total[leg["home"]] += leg["goals"][0]
        total[leg["away"]] += leg["goals"][1]
    if len(played) >= n_legs:
        last = played[-1]
        if total[a] != total[b]:
            tie["winner"] = a if total[a] > total[b] else b
        elif last["shootout"]:
            tie["winner"] = last[last["shootout"]]
    elif played:
        tie["first_leg"] = [total[a], total[b]]
    return tie


def _host_first(params, x, y, rnd, lower=frozenset()):
    """Copa rule: in a one-leg tie a lower-division side hosts; otherwise the drawn order stands."""
    if rnd.get("host") == "lower_division" and rnd.get("legs", 1) == 1 and not rnd.get("neutral", False):
        if (y in lower) and (x not in lower):
            return y, x
    return x, y


def _run(cup: dict, params: dict, n_sims: int, seed: int):
    """(cup wins per team, home-side advances per current-round tie)."""
    rng = np.random.default_rng(seed)
    wins: dict[str, int] = {}
    home_through = [0] * len(cup["current_round"])
    lower = frozenset(cup.get("lower_division", []))
    for _ in range(n_sims):
        alive = [t["winner"] or play_tie(params, t["home"], t["away"], t.get("legs", 1), t.get("neutral", False), rng,
                                         t.get("first_leg")) for t in cup["current_round"]]
        for i, (tie, winner) in enumerate(zip(cup["current_round"], alive)):
            home_through[i] += winner == tie["home"]
        for rnd in cup["later_rounds"]:
            if cup.get("draw") == "random":
                rng.shuffle(alive)
            pairs = [_host_first(params, alive[i], alive[i + 1], rnd, lower) for i in range(0, len(alive), 2)]
            alive = [play_tie(params, a, b, rnd.get("legs", 1), rnd.get("neutral", False), rng) for a, b in pairs]
        if len(alive) != 1:
            raise ValueError(f"bracket does not end in one winner: {alive}")
        wins[alive[0]] = wins.get(alive[0], 0) + 1
    return wins, home_through


def simulate_knockout(cup: dict, params: dict, n_sims: int = 10_000, seed: int = 0) -> dict[str, float]:
    """P(winning the cup) for every team still alive."""
    wins, _ = _run(cup, params, n_sims, seed)
    return {team: n / n_sims for team, n in wins.items()}


def knockout_odds(cup: dict, params: dict, n_sims: int = 10_000, seed: int = 0) -> dict:
    """Current-round ties with P(home side goes through), and P(winning) for every team still alive."""
    wins, home_through = _run(cup, params, n_sims, seed)
    ties = [{"home": t["home"], "away": t["away"], "legs": t.get("legs", 1), "winner": t.get("winner"),
             "p_home": n / n_sims} for t, n in zip(cup["current_round"], home_through)]
    alive = [t["winner"] or side for t in cup["current_round"] for side in ((t["home"], t["away"]) if not t["winner"] else ())]
    alive += [t["winner"] for t in cup["current_round"] if t["winner"]]
    teams = sorted(({"name": n, "p_win": wins.get(n, 0) / n_sims} for n in dict.fromkeys(alive)), key=lambda r: -r["p_win"])
    return {"ties": ties, "teams": teams}
