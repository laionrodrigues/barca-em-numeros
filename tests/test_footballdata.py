import json
from pathlib import Path

import pytest

from barca import footballdata
from barca.footballdata import FetchError, fetch_matches, parse_matches, team_short_names

PAYLOAD = json.loads(Path("tests/fixtures/fd_matches.json").read_text(encoding="utf-8"))


def test_parse_statuses():
    matches, warnings = parse_matches(PAYLOAD, "PD")
    assert len(matches) == 4
    assert sum(m.finished for m in matches) == 2
    remaining = [m for m in matches if not m.finished]
    assert all(m.home_goals is None and m.away_goals is None for m in remaining)
    assert len(warnings) == 1 and "CA Osasuna" in warnings[0]


def test_parse_fields():
    m = parse_matches(PAYLOAD, "PD")[0][0]
    assert m.utc_date.tzinfo is not None
    assert (m.competition, m.stage, m.matchday) == ("PD", "REGULAR_SEASON", 1)
    assert (m.home, m.away, m.home_goals, m.away_goals) == ("FC Barcelona", "Real Madrid CF", 2, 1)


def test_team_short_names():
    names = team_short_names(PAYLOAD)
    assert names["FC Barcelona"] == "Barça"
    assert names["CA Osasuna"] == "Osasuna"


class FakeResponse:
    def __init__(self, status, body=None):
        self.status_code = status
        self._body = body or {}
        self.text = json.dumps(self._body)

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, headers=None, params=None, timeout=None):
        self.calls.append((url, headers, params))
        return self.responses.pop(0)


def test_fetch_retries_once_on_429(monkeypatch):
    monkeypatch.setattr(footballdata.time, "sleep", lambda s: None)
    session = FakeSession([FakeResponse(429), FakeResponse(200, PAYLOAD)])
    assert fetch_matches("PD", "tok", 2026, session=session) == PAYLOAD
    assert len(session.calls) == 2
    url, headers, params = session.calls[0]
    assert url.endswith("/competitions/PD/matches")
    assert headers == {"X-Auth-Token": "tok"} and params == {"season": 2026}


def test_fetch_raises_on_403(monkeypatch):
    monkeypatch.setattr(footballdata.time, "sleep", lambda s: None)
    with pytest.raises(FetchError, match="403"):
        fetch_matches("PD", "tok", 2025, session=FakeSession([FakeResponse(403, {"message": "restricted"})]))


def test_shootout_uses_regular_time_score():
    payload = {"matches": [{
        "utcDate": "2026-03-10T20:00:00Z", "status": "FINISHED", "matchday": None, "stage": "LAST_16",
        "homeTeam": {"name": "A", "shortName": "A"}, "awayTeam": {"name": "B", "shortName": "B"},
        "score": {"duration": "PENALTY_SHOOTOUT", "fullTime": {"home": 7, "away": 6},
                  "regularTime": {"home": 1, "away": 1}, "penalties": {"home": 6, "away": 5}}}]}
    m = parse_matches(payload, "CL")[0][0]
    assert (m.home_goals, m.away_goals) == (1, 1)


def test_fetch_wraps_network_errors(monkeypatch):
    import requests
    monkeypatch.setattr(footballdata.time, "sleep", lambda s: None)

    class Broken:
        def get(self, *a, **k):
            raise requests.ConnectionError("boom")

    with pytest.raises(FetchError, match="boom"):
        fetch_matches("PD", "tok", 2026, session=Broken())


def test_future_knockout_with_unknown_teams_is_remaining_not_a_crash():
    payload = {"matches": [{
        "utcDate": "2027-03-10T20:00:00Z", "status": "TIMED", "matchday": None, "stage": "LAST_16",
        "homeTeam": {"name": None, "shortName": None}, "awayTeam": {"name": None, "shortName": None},
        "score": {"fullTime": {"home": None, "away": None}}}]}
    matches, warnings = parse_matches(payload, "CL")
    assert matches == [] and warnings == []


def test_knockout_leg_keeps_extra_time_goals_and_shootout_side():
    payload = {"matches": [
        {"utcDate": "2026-02-25T20:00:00Z", "status": "FINISHED", "stage": "PLAYOFFS", "matchday": 2,
         "homeTeam": {"name": "Juventus FC"}, "awayTeam": {"name": "Galatasaray SK"},
         "score": {"winner": "HOME_TEAM", "duration": "EXTRA_TIME", "fullTime": {"home": 3, "away": 2},
                   "regularTime": {"home": 3, "away": 0}, "extraTime": {"home": 0, "away": 2}}},
        {"utcDate": "2026-03-11T20:00:00Z", "status": "FINISHED", "stage": "LAST_16", "matchday": 2,
         "homeTeam": {"name": "A"}, "awayTeam": {"name": "B"},
         "score": {"winner": "AWAY_TEAM", "duration": "PENALTY_SHOOTOUT", "fullTime": {"home": 5, "away": 6},
                   "regularTime": {"home": 1, "away": 1}, "extraTime": {"home": 0, "away": 0},
                   "penalties": {"home": 4, "away": 5}}},
        {"utcDate": "2026-03-11T20:00:00Z", "status": "FINISHED", "stage": "LAST_16", "matchday": 2,
         "homeTeam": {"name": "C"}, "awayTeam": {"name": "D"},
         "score": {"winner": "HOME_TEAM", "duration": "REGULAR", "fullTime": {"home": 2, "away": 0}}}]}
    et, pens, regular = parse_matches(payload, "CL")[0]
    assert (et.home_goals, et.away_goals, et.aet, et.shootout) == (3, 0, (3, 2), None)
    assert (pens.home_goals, pens.aet, pens.shootout) == (1, (1, 1), "away")
    assert (regular.aet, regular.shootout) == (None, None)
