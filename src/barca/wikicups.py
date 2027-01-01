"""Copa del Rey and Supercopa brackets, read from the match boxes on their Wikipedia pages.

Each round is a section whose heading is the round's name ("Round of 16", "Semi-finals").
The current round is the last one that has a match box with both teams known; its ties
(with results so far) and the format of the rounds after it make the cup for the simulation.
"""

import re

import requests

from barca.cups import tie_from_legs
from barca.scorers import USER_AGENT, WIKI_API, ParseError, match_club

TOKEN = re.compile(r"^(=+)[ \t]*(.*?)[ \t]*=+[ \t]*$|\{\{\s*football box", re.M | re.I)
LINK = re.compile(r"\[\[\s*([^|\]]+?)\s*(?:\|[^\]]*)?\]\]")
TIER = re.compile(r"\((\d)\)")
SCORE = re.compile(r"(\d+)\s*[–-]\s*(\d+)")


def fetch_wikitext(page: str, session=None) -> str:
    session = session or requests.Session()
    resp = session.get(WIKI_API, timeout=30, headers={"User-Agent": USER_AGENT}, params={
        "action": "parse", "page": page, "prop": "wikitext", "format": "json", "formatversion": 2, "redirects": 1})
    resp.raise_for_status()
    return resp.json()["parse"]["wikitext"]


def _template(text: str, start: int) -> str:
    depth, i = 0, start
    while i < len(text):
        if text.startswith("{{", i):
            depth, i = depth + 1, i + 2
        elif text.startswith("}}", i):
            depth, i = depth - 1, i + 2
            if depth == 0:
                return text[start:i]
        else:
            i += 1
    raise ParseError("a football box is not closed")


def _fields(box: str) -> dict[str, str]:
    out = {}
    for line in box.splitlines():
        line = line.strip()
        if line.startswith("|") and "=" in line:
            key, _, value = line[1:].partition("=")
            out[key.strip().lower()] = value.strip()
    return out


def _team(value: str) -> tuple[str, int | None] | None:
    """(Wikipedia name, division) of one side; None while it is still "X or Y"."""
    plain = value.replace("'''", "")
    if " or " in plain:
        return None
    link = LINK.search(plain)
    name = link.group(1) if link else TIER.sub("", plain).strip()
    tier = TIER.search(plain)
    return (name, int(tier.group(1)) if tier else None) if name else None


def _legs_by_round(wikitext: str, names: list[str]) -> dict[str, list[dict]]:
    rounds: dict[str, list[dict]] = {}
    current = None
    for m in TOKEN.finditer(wikitext):
        if m.group(1):
            if m.group(2) in names:
                current = m.group(2)
            elif len(m.group(1)) == 2:
                current = None  # another top-level section (scorers, references)
            continue
        if current is None:
            continue
        f = _fields(_template(wikitext, m.start()))
        home, away = _team(f.get("team1", "")), _team(f.get("team2", ""))
        if home and away:
            score, pens = SCORE.search(f.get("score", "")), SCORE.search(f.get("penaltyscore", ""))
            rounds.setdefault(current, []).append({
                "home": home, "away": away, "goals": (int(score[1]), int(score[2])) if score else None,
                "shootout": ("home" if int(pens[1]) > int(pens[2]) else "away") if pens else None})
    return rounds


def cup_from_wikitext(wikitext: str, cfg: dict, laliga: list[str]) -> dict:
    """The cup in the shape cups.knockout_odds takes. Top-flight names become football-data names."""
    names = [r["name"] for r in cfg["rounds"]]
    found = _legs_by_round(wikitext, names)
    drawn = [i for i, n in enumerate(names) if n in found]
    if not drawn:
        raise ParseError(f"no drawn round found (looked for {names})")
    idx = drawn[-1]
    rnd, lower = cfg["rounds"][idx], set()

    def club(side):
        name, tier = side
        if tier in (None, 1):
            return match_club(name, laliga)
        lower.add(name)  # lower-division sides keep their Wikipedia name; the model gives them a default strength
        return name

    pairs: dict[frozenset, list[dict]] = {}
    for leg in found[names[idx]]:
        leg = {**leg, "home": club(leg["home"]), "away": club(leg["away"])}
        pairs.setdefault(frozenset((leg["home"], leg["away"])), []).append(leg)
    ties = [tie_from_legs(legs, rnd.get("legs", 1), rnd.get("neutral", False)) for legs in pairs.values()]
    return {"draw": cfg["draw"], "current_round": ties, "later_rounds": cfg["rounds"][idx + 1:],
            "lower_division": sorted(lower)}
