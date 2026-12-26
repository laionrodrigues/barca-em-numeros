from pathlib import Path

import pytest

from barca.scorers import ParseError, fetch_scorers_section, match_club, parse_scorers, simulate_scorers
from tests.synth import LALIGA_NAMES

FIXTURE = Path("tests/fixtures/wiki_scorers.txt").read_text(encoding="utf-8")


def test_parse_real_fixture():
    rows = parse_scorers(FIXTURE)
    assert len(rows) == 11
    assert rows[0] == {"player": "Raphinha", "club": "Barcelona", "goals": 24}
    by_name = {r["player"]: r for r in rows}
    assert by_name["Fermín López"]["goals"] == 10
    assert "Roberto Fernández" in by_name
    assert by_name["Álex Grimaldo"]["club"] == "Atlético Madrid"
    assert rows[-1] == {"player": "Georges Mikautadze", "club": "Villarreal", "goals": 8}


def test_parse_bad_header_raises():
    with pytest.raises(ParseError):
        parse_scorers(FIXTURE.replace("!Club", "!Team"))


class FakeResponse:
    status_code = 200

    def __init__(self, body):
        self._body = body

    def json(self):
        return self._body

    def raise_for_status(self):
        pass


class FakeSession:
    def get(self, url, params=None, headers=None, timeout=None):
        return FakeResponse({"parse": {"wikitext": "x\n===Top goalscorers===\nT\n===Hat-tricks===\ny"}})


def test_fetch_slices_section():
    section = fetch_scorers_section(session=FakeSession())
    assert "T" in section and "Hat-tricks" not in section


def test_match_club_known():
    for club in {r["club"] for r in parse_scorers(FIXTURE)}:
        assert match_club(club, LALIGA_NAMES) in LALIGA_NAMES
    assert match_club("Barcelona", LALIGA_NAMES) == "FC Barcelona"
    assert match_club("Athletic Bilbao", LALIGA_NAMES + ["Athletic Club"]) == "Athletic Club"


def test_match_club_unknown_or_ambiguous_raises():
    with pytest.raises(ValueError, match="Getafe"):
        match_club("Getafe", LALIGA_NAMES)
    with pytest.raises(ValueError, match="Madrid"):
        match_club("Madrid", ["Real Madrid CF", "Club Atlético de Madrid"])


def _scorer(player, team, goals):
    return {"player": player, "club": team, "team": team, "goals": goals}


def test_simulate_no_remaining():
    out = simulate_scorers([_scorer("P1", "A", 12), _scorer("P2", "B", 9)], {"A": 10, "B": 10}, {"A": 0, "B": 0}, n_sims=500)
    assert out[0]["exp_final"] == 12 and out[0]["p_pichichi"] == 1.0
    assert out[1]["p_pichichi"] == 0.0


def test_simulate_tie_splits():
    out = simulate_scorers([_scorer("P1", "A", 10), _scorer("P2", "B", 10)], {"A": 10, "B": 10}, {"A": 0, "B": 0}, n_sims=100)
    assert [o["p_pichichi"] for o in out] == [0.5, 0.5]


def test_unquoted_rowspan_is_understood():
    text = """{| class="wikitable"
! Rank !! Player !! Club !! Goals
|-
| rowspan=2 | 1
| Ana
| Barcelona
| rowspan=2 | 10
|-
| Bia
| Getafe
|}"""
    text = text.replace("! Rank !! Player !! Club !! Goals", "! Rank\n! Player\n! Club\n! Goals")
    assert [(r["player"], r["goals"]) for r in parse_scorers(text)] == [("Ana", 10), ("Bia", 10)]


def test_non_numeric_goals_is_a_parse_error():
    text = "{|\n! Rank\n! Player\n! Club\n! Goals\n|-\n| 1\n| Ana\n| Barcelona\n| ten\n|}"
    with pytest.raises(ParseError, match="goals"):
        parse_scorers(text)


def test_no_scorers_to_simulate_is_a_clear_error():
    with pytest.raises(ValueError, match="no scorers"):
        simulate_scorers([], {}, {}, n_sims=10)


def test_deportivo_alias():
    from barca.scorers import match_club
    assert match_club("Deportivo de A Coruña", ["RC Deportivo La Coruña", "Deportivo Alavés"]) == "RC Deportivo La Coruña"
