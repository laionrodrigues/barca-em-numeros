"""football-data.org v4 client (free tier) and the Match type used everywhere."""

import time
from dataclasses import dataclass
from datetime import datetime

import requests

BASE_URL = "https://api.football-data.org/v4"
COMPETITIONS = ["PD", "PL", "BL1", "SA", "FL1", "DED", "PPL", "CL"]
CURRENT_SEASON = 2026
CALL_GAP_SECONDS = 6.5  # free tier allows 10 calls/minute

FINISHED = {"FINISHED", "AWARDED"}
REMAINING = {"SCHEDULED", "TIMED", "POSTPONED", "IN_PLAY", "PAUSED", "SUSPENDED"}


class FetchError(Exception):
    pass


@dataclass(frozen=True)
class Match:
    utc_date: datetime
    competition: str
    stage: str
    matchday: int | None
    home: str
    away: str
    home_goals: int | None
    away_goals: int | None
    aet: tuple[int, int] | None = None  # goals after extra time, when it was played (knockout ties)
    shootout: str | None = None  # "home" or "away": who won the penalty shootout

    @property
    def finished(self) -> bool:
        return self.home_goals is not None


def parse_matches(payload: dict, competition: str) -> tuple[list[Match], list[str]]:
    """Finished and still-to-play matches; cancelled ones are dropped. Returns (matches, warnings)."""
    matches, warnings = [], []
    for m in payload.get("matches", []):
        status = m["status"]
        home, away = m["homeTeam"]["name"], m["awayTeam"]["name"]
        if not (home and away):
            continue  # knockout fixture whose teams are not decided yet
        score = m.get("score") or {}
        full = score.get("fullTime") or {}
        aet = shootout = None
        if score.get("duration") not in (None, "REGULAR") and score.get("regularTime"):
            extra = score.get("extraTime") or {}
            aet = (full["home"], full["away"]) if score["duration"] == "EXTRA_TIME" else tuple(
                score["regularTime"][s] + (extra.get(s) or 0) for s in ("home", "away"))
            if score["duration"] == "PENALTY_SHOOTOUT":
                shootout = {"HOME_TEAM": "home", "AWAY_TEAM": "away"}.get(score.get("winner"))
            full = score["regularTime"]  # fullTime includes extra time and shootout goals; the model is per 90 minutes
        hg, ag = full.get("home"), full.get("away")
        if status in FINISHED:
            if hg is None or ag is None:
                warnings.append(f"{competition}: {home} v {away} marked {status} without a score, skipped")
                continue
        elif status in REMAINING:
            hg = ag = None
        else:
            continue
        matches.append(Match(
            utc_date=datetime.fromisoformat(m["utcDate"].replace("Z", "+00:00")),
            competition=competition, stage=m.get("stage") or "", matchday=m.get("matchday"),
            home=home, away=away, home_goals=hg, away_goals=ag, aet=aet, shootout=shootout,
        ))
    return matches, warnings


def team_short_names(payload: dict) -> dict[str, str]:
    names = {}
    for m in payload.get("matches", []):
        for side in ("homeTeam", "awayTeam"):
            team = m[side]
            if team.get("name"):
                names[team["name"]] = team.get("shortName") or team["name"]
    return names


def fetch_matches(code: str, token: str, season: int, session=None) -> dict:
    """Raw JSON of every match of one competition-season. Sleeps after each call to respect the rate limit."""
    session = session or requests.Session()
    url = f"{BASE_URL}/competitions/{code}/matches"
    for attempt in range(2):
        try:
            resp = session.get(url, headers={"X-Auth-Token": token}, params={"season": season}, timeout=30)
        except requests.RequestException as e:
            raise FetchError(f"{code} {season}: {e}") from e
        time.sleep(CALL_GAP_SECONDS)
        if resp.status_code == 429 and attempt == 0:
            time.sleep(60)
            continue
        if resp.status_code != 200:
            raise FetchError(f"{code} {season}: HTTP {resp.status_code} {resp.text[:200]}")
        return resp.json()
    raise FetchError(f"{code} {season}: still rate-limited after retry")
