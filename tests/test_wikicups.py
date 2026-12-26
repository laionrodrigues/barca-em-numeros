from pathlib import Path

import pytest

from barca.scorers import ParseError
from barca.wikicups import cup_from_wikitext

LALIGA = ["FC Barcelona", "Club Atlético de Madrid", "Real Betis Balompié", "CA Osasuna", "Real Madrid CF",
          "Real Sociedad de Fútbol", "Sevilla FC"]
COPA = {"draw": "random", "rounds": [
    {"name": "Round of 32", "legs": 1, "host": "lower_division"},
    {"name": "Round of 16", "legs": 1, "host": "lower_division"},
    {"name": "Quarter-finals", "legs": 1, "host": "lower_division"},
    {"name": "Semi-finals", "legs": 2},
    {"name": "Final", "legs": 1, "neutral": True}]}
SUPERCOPA = {"draw": "fixed", "rounds": [{"name": "Semi-finals", "legs": 1, "neutral": True},
                                         {"name": "Final", "legs": 1, "neutral": True}]}


def _text(name):
    return (Path(__file__).parent / "fixtures" / name).read_text(encoding="utf-8")


def test_copa_current_round_is_the_last_one_drawn():
    cup = cup_from_wikitext(_text("wiki_copa.txt"), COPA, LALIGA)
    assert cup["current_round"] == [
        {"home": "CF Rayo Majadahonda", "away": "Club Atlético de Madrid", "legs": 1, "neutral": False, "winner": None},
        {"home": "CD Tenerife", "away": "FC Barcelona", "legs": 1, "neutral": False, "winner": None}]
    assert [r["name"] for r in cup["later_rounds"]] == ["Quarter-finals", "Semi-finals", "Final"]
    assert cup["draw"] == "random"
    assert cup["lower_division"] == ["CD Tenerife", "CF Rayo Majadahonda"]


def test_copa_results_and_shootouts_give_winners():
    text = _text("wiki_copa.txt").split("==Round of 16==")[0]
    cup = cup_from_wikitext(text, COPA, LALIGA)
    assert [t["winner"] for t in cup["current_round"]] == ["Real Betis Balompié", "CD Tenerife"]


def test_supercopa_semis_decided_and_undrawn_final_skipped():
    cup = cup_from_wikitext(_text("wiki_supercopa.txt"), SUPERCOPA, LALIGA)
    assert [(t["home"], t["away"], t["winner"]) for t in cup["current_round"]] == [
        ("FC Barcelona", "Club Atlético de Madrid", "Club Atlético de Madrid"),
        ("Real Sociedad de Fútbol", "Real Madrid CF", "Real Madrid CF")]
    assert cup["current_round"][0]["neutral"] is True
    assert [r["name"] for r in cup["later_rounds"]] == ["Final"]


def test_two_leg_semi_after_the_first_leg():
    text = """==Semi-finals==
{{football box collapsible
|team1=[[Sevilla FC|Sevilla]] (1)
|score=2–0
|team2=[[FC Barcelona|Barcelona]] (1)
}}
{{football box collapsible
|team1=[[FC Barcelona|Barcelona]] (1)
|score=
|team2=[[Sevilla FC|Sevilla]] (1)
}}
"""
    cup = cup_from_wikitext(text, COPA, LALIGA)
    assert cup["current_round"] == [{"home": "Sevilla FC", "away": "FC Barcelona", "legs": 2, "neutral": False,
                                     "winner": None, "first_leg": [2, 0]}]


def test_no_drawn_round_is_a_parse_error():
    with pytest.raises(ParseError):
        cup_from_wikitext("==Quarter-finals==\nTo be drawn.\n", COPA, LALIGA)


def test_unknown_top_flight_club_is_a_parse_error():
    text = "==Final==\n{{football box\n|team1=[[Atlantis FC|Atlantis]] (1)\n|score=\n|team2=[[FC Barcelona]] (1)\n}}\n"
    with pytest.raises(ValueError):
        cup_from_wikitext(text, COPA, LALIGA)
