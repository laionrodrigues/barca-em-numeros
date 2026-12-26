"""Pichichi race: La Liga top scorers from Wikipedia, projected to the end of the season."""

import re
import unicodedata

import numpy as np
import requests

WIKI_API = "https://en.wikipedia.org/w/api.php"
WIKI_PAGE = "2026–27 La Liga"
USER_AGENT = "barca-em-numeros/0.1 (portfolio project)"
SECTION = "===Top goalscorers==="
HEADER = ["Rank", "Player", "Club", "Goals"]
CLUB_ALIASES = {"athletic bilbao": "Athletic Club", "a coruna deportivo": "RC Deportivo La Coruña"}
STOPWORDS = {"fc", "cf", "club", "de", "ca", "rcd", "cd", "ud", "sd", "rc", "sad"}


class ParseError(Exception):
    pass


def fetch_scorers_section(session=None) -> str:
    session = session or requests.Session()
    resp = session.get(WIKI_API, timeout=30, headers={"User-Agent": USER_AGENT}, params={
        "action": "parse", "page": WIKI_PAGE, "prop": "wikitext", "format": "json", "formatversion": 2})
    resp.raise_for_status()
    text = resp.json()["parse"]["wikitext"]
    start = text.find(SECTION)
    if start < 0:
        raise ParseError(f"section {SECTION} not found on {WIKI_PAGE}")
    end = text.find("\n==", start + len(SECTION))
    return text[start:] if end < 0 else text[start:end]


def _clean(cell: str) -> str:
    cell = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", "", cell, flags=re.S)
    cell = re.sub(r"\{\{#invoke:[^}]*\}\}", "", cell)
    cell = re.sub(r"\{\{nobreak\|([^}]*)\}\}", r"\1", cell, flags=re.I)
    cell = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", cell)
    return cell.strip()


def _split_attrs(cell: str) -> tuple[str, str]:
    """'rowspan="2"|10' -> ('rowspan="2"', '10'); cells without attributes return ('', cell)."""
    m = re.match(r'^((?:\s*[\w-]+=(?:"[^"]*"|\'[^\']*\'|[^\s|"\']+))+)\s*\|(.*)$', cell)
    return (m.group(1), m.group(2)) if m else ("", cell)


def parse_scorers(wikitext: str) -> list[dict]:
    start, end = wikitext.find("{|"), wikitext.find("|}")
    if start < 0 or end < 0:
        raise ParseError("no wikitable found")
    rows = wikitext[start:end].split("\n|-")
    header = [_clean(line[1:]) for line in rows[0].splitlines() if line.startswith("!")]
    if header != HEADER:
        raise ParseError(f"unexpected header {header}")
    carry: dict[int, list] = {}  # column -> [value, rows still covered]
    out = []
    for row in rows[1:]:
        cells = [line[1:] for line in row.splitlines() if line.startswith("|")]
        values = []
        for col in range(len(HEADER)):
            if carry.get(col, [None, 0])[1] > 0:
                carry[col][1] -= 1
                values.append(carry[col][0])
                continue
            if not cells:
                raise ParseError(f"row has too few cells: {row!r}")
            attrs, content = _split_attrs(cells.pop(0))
            value = _clean(content)
            span = re.search(r'rowspan=["\']?(\d+)', attrs)
            if span:
                carry[col] = [value, int(span.group(1)) - 1]
            values.append(value)
        if not values[3].isdigit():
            raise ParseError(f"goals is not a number for {values[1]!r}: {values[3]!r}")
        out.append({"player": values[1], "club": values[2], "goals": int(values[3])})
    if not out:
        raise ParseError("no scorers found")
    return out


def _tokens(name: str) -> set[str]:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return set(re.findall(r"[a-z0-9]+", plain)) - STOPWORDS


def match_club(club: str, team_names: list[str]) -> str:
    """The one football-data team a Wikipedia club name refers to; ValueError if none or several."""
    alias = CLUB_ALIASES.get(" ".join(sorted(_tokens(club))))
    if alias in team_names:
        return alias
    wanted = _tokens(club)
    exact = [t for t in team_names if _tokens(t) == wanted]
    found = exact or [t for t in team_names if wanted <= _tokens(t)]
    if len(found) != 1:
        raise ValueError(f"club '{club}' matches {len(found)} teams {found}; add it to CLUB_ALIASES")
    return found[0]


def simulate_scorers(scorers: list[dict], played: dict[str, int], remaining: dict[str, int],
                     n_sims: int = 10_000, seed: int = 0) -> list[dict]:
    """Final goals per player: current goals + Poisson(goals per club match x club matches left)."""
    # shortcut: ignores injuries, minutes and players outside the Wikipedia table; upgrade with minutes data
    if not scorers:
        raise ValueError("no scorers to simulate (none could be matched to a La Liga team)")
    rng = np.random.default_rng(seed)
    finals = np.column_stack([
        s["goals"] + rng.poisson(s["goals"] / max(played[s["team"]], 1) * remaining[s["team"]], n_sims)
        for s in scorers])
    best = finals == finals.max(axis=1, keepdims=True)
    share = (best / best.sum(axis=1, keepdims=True)).mean(axis=0)  # a shared title splits the probability
    return [{**s, "exp_final": float(finals[:, i].mean()), "p10": float(np.percentile(finals[:, i], 10)),
             "p90": float(np.percentile(finals[:, i], 90)), "p_pichichi": float(share[i])}
            for i, s in enumerate(scorers)]
