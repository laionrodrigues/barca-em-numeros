"""Barça's title chances over the season: one point a day from the daily build, plus weekly points
rebuilt from the past for La Liga and the Champions League (the cups' past brackets are not available).

python -m barca.history  rebuilds the weekly points into site/data/history.json from data/raw.
"""

import dataclasses
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from barca import BARCA
from barca.champions import champions_table
from barca.footballdata import Match
from barca.league import simulate_league
from barca.model import fit

KEYS = ("laliga", "champions", "copa_del_rey", "supercopa", "at_least_one")


def as_of(matches: list[Match], day: date) -> list[Match]:
    """The same fixtures as they stood at the start of `day`: later results become unplayed."""
    return [m if m.utc_date.date() < day else dataclasses.replace(m, home_goals=None, away_goals=None, aet=None, shootout=None)
            for m in matches]


def backfill(everything: list[Match], current: dict[str, list[Match]], start: date, end: date,
             n_sims: int = 2000) -> list[dict]:
    """Weekly La Liga and Champions League title chances from `start` to `end`, each from what was known that day."""
    points, day = [], start
    while day <= end:
        params = fit([m for m in everything if m.finished and m.utc_date.date() < day], day)
        league = simulate_league(as_of(current["PD"], day), params, n_sims)
        cl = champions_table(as_of(current.get("CL", []), day), params, n_sims)
        points.append({"date": day.isoformat(),
                       "laliga": next(r["p_title"] for r in league["teams"] if r["name"] == BARCA),
                       "champions": cl["p_win"].get(BARCA, 0.0),
                       "copa_del_rey": None, "supercopa": None, "at_least_one": None})
        day += timedelta(days=7)
    return points


def upsert(history: list[dict], point: dict) -> list[dict]:
    """History with `point` replacing any point of the same day, in date order."""
    return sorted([p for p in history if p["date"] != point["date"]] + [point], key=lambda p: p["date"])


def main() -> None:
    from barca.build import _load_payloads, _write
    from barca.footballdata import CURRENT_SEASON, parse_matches
    payloads = _load_payloads(Path("data/raw"), True, None, [])
    everything, current = [], {}
    for (code, season), payload in payloads.items():
        parsed, _ = parse_matches(payload, code)
        everything += parsed
        if season == CURRENT_SEASON:
            current[code] = parsed
    first = min(m.utc_date.date() for m in current["PD"])
    today = datetime.now(timezone.utc).date()
    path = Path("site/data/history.json")
    history = json.loads(path.read_text(encoding="utf-8"))["points"] if path.is_file() else []
    known = {p["date"] for p in history}  # daily points from the build are richer: keep them
    for point in backfill(everything, current, first + timedelta(days=14), today - timedelta(days=1)):
        if point["date"] not in known:
            history = upsert(history, point)
    _write(path.parent, path.name, {"points": history})
    print(f"{len(history)} points")


if __name__ == "__main__":
    main()
