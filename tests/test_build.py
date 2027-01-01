import json
import math

import pytest

from barca.build import load_token, main
from tests.synth import write_demo_raw

TITLE_KEYS = {"laliga", "champions", "copa_del_rey", "supercopa", "at_least_one"}


def _run(tmp_path, *extra):
    return main(["--offline", "--raw", str(tmp_path / "raw"), "--out", str(tmp_path / "out"),
                 "--sims", "300", "--today", "2026-12-21", *extra])


def _read(tmp_path, name):
    return json.loads((tmp_path / "out" / name).read_text(encoding="utf-8"))


def test_offline_build_writes_all_files(tmp_path):
    write_demo_raw(tmp_path / "raw")
    assert _run(tmp_path) == 0
    titles = _read(tmp_path, "titles.json")
    assert set(titles) == TITLE_KEYS
    assert all(0 <= v <= 1 for v in titles.values())
    others = [titles[k] for k in TITLE_KEYS - {"at_least_one"}]
    assert titles["at_least_one"] == pytest.approx(1 - math.prod(1 - p for p in others), abs=1e-3)
    params = _read(tmp_path, "params.json")
    assert "PD" in params["teams"]["FC Barcelona"]["competitions"]
    league = _read(tmp_path, "league.json")
    assert all(0 <= r["p_title"] <= 1 and r["short"] for r in league["teams"])
    players = _read(tmp_path, "scorers.json")["players"]
    assert players[0]["team"] == "FC Barcelona" and 0 <= players[0]["p_pichichi"] <= 1
    meta = _read(tmp_path, "meta.json")
    assert meta["data_through"] and meta["cups_updated"] == "2026-12-21"


def test_failed_section_keeps_previous_file(tmp_path):
    write_demo_raw(tmp_path / "raw")
    (tmp_path / "raw" / "wiki_scorers.txt").unlink()
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "scorers.json").write_text('{"players": [], "marker": 1}', encoding="utf-8")
    assert _run(tmp_path) == 0
    assert _read(tmp_path, "scorers.json")["marker"] == 1
    assert any("scorers" in w for w in _read(tmp_path, "meta.json")["warnings"])


def test_load_token(tmp_path):
    dotenv = tmp_path / ".env"
    dotenv.write_text("FOOTBALL_DATA_TOKEN=abc\n", encoding="utf-8")
    assert load_token({"FOOTBALL_DATA_TOKEN": "env"}, dotenv) == "env"
    assert load_token({}, dotenv) == "abc"
    assert load_token({}, tmp_path / "missing") is None


def test_online_without_token_exits_2(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("FOOTBALL_DATA_TOKEN", raising=False)
    assert main(["--raw", str(tmp_path / "raw"), "--out", str(tmp_path / "out")]) == 2


def test_broken_cups_file_is_a_warning(tmp_path):
    write_demo_raw(tmp_path / "raw")
    bad = tmp_path / "cups.json"
    bad.write_text("{not json", encoding="utf-8")
    assert _run(tmp_path, "--cups", str(bad)) == 0
    assert (tmp_path / "out" / "league.json").is_file()
    assert any("cups" in w for w in _read(tmp_path, "meta.json")["warnings"])


def _online(tmp_path, monkeypatch, failing=()):
    """Online build with the APIs replaced by the demo raw files; codes in `failing` raise FetchError."""
    from barca import build
    from barca.footballdata import FetchError
    write_demo_raw(tmp_path / "demo")
    monkeypatch.setenv("FOOTBALL_DATA_TOKEN", "tok")

    def fake_fetch(code, token, season):
        path = tmp_path / "demo" / f"{code}_{season}.json"
        if code in failing or not path.is_file():
            raise FetchError(f"{code} {season}: HTTP 500")
        return json.loads(path.read_text(encoding="utf-8"))

    monkeypatch.setattr(build, "fetch_matches", fake_fetch)
    monkeypatch.setattr(build, "fetch_scorers_section", lambda: (tmp_path / "demo" / "wiki_scorers.txt").read_text(encoding="utf-8"))
    monkeypatch.setattr(build, "fetch_wikitext", lambda page: (
        tmp_path / "demo" / ("wiki_supercopa.txt" if "Supercopa" in page else "wiki_copa_del_rey.txt")).read_text(encoding="utf-8"))
    return main(["--raw", str(tmp_path / "raw"), "--out", str(tmp_path / "out"), "--sims", "200", "--today", "2026-12-21"])


def test_minor_league_failure_is_not_fatal(tmp_path, monkeypatch):
    assert _online(tmp_path, monkeypatch, failing={"PL"}) == 0
    meta = _read(tmp_path, "meta.json")
    assert any("PL" in w for w in meta["warnings"])
    assert not any(w.startswith("matches failed") for w in meta["warnings"])


def test_failed_title_input_keeps_previous_value_only(tmp_path):
    write_demo_raw(tmp_path / "raw")
    (tmp_path / "out").mkdir()
    previous = {"laliga": 0.123, "champions": 0.2, "copa_del_rey": 0.777, "supercopa": 0.666, "at_least_one": 0.9}
    (tmp_path / "out" / "titles.json").write_text(json.dumps(previous), encoding="utf-8")
    bad = tmp_path / "cups.json"
    bad.write_text("{not json", encoding="utf-8")
    assert _run(tmp_path, "--cups", str(bad)) == 0
    titles = _read(tmp_path, "titles.json")
    assert titles["copa_del_rey"] == 0.777 and titles["supercopa"] == 0.666
    assert titles["laliga"] != 0.123


def test_competition_files_and_demo_flag(tmp_path):
    write_demo_raw(tmp_path / "raw")
    assert _run(tmp_path) == 0
    assert len(_read(tmp_path, "champions.json")["teams"]) == 36
    cups = _read(tmp_path, "cups.json")
    assert len(cups["copa_del_rey"]["ties"]) == 2 and len(cups["supercopa"]["ties"]) == 2
    assert cups["supercopa"]["ties"][0]["winner"] == "FC Barcelona"
    assert {t["name"] for t in cups["supercopa"]["teams"]} == {"FC Barcelona", "Real Madrid CF", "CA Osasuna"}
    assert _read(tmp_path, "meta.json")["demo"] is True


def test_unreadable_cups_file_gives_one_warning(tmp_path):
    write_demo_raw(tmp_path / "raw")
    bad = tmp_path / "cups.json"
    bad.write_text("{not json", encoding="utf-8")
    assert _run(tmp_path, "--cups", str(bad)) == 0
    assert len([w for w in _read(tmp_path, "meta.json")["warnings"] if "cups" in w]) == 1


def test_current_season_short_names_win(tmp_path):
    write_demo_raw(tmp_path / "raw")
    current = json.loads((tmp_path / "raw" / "PD_2026.json").read_text(encoding="utf-8"))
    for m in current["matches"]:
        for side in ("homeTeam", "awayTeam"):
            m[side]["shortName"] = "OLD " + m[side]["name"]
    previous = {"matches": [{**m, "utcDate": m["utcDate"].replace("2026", "2025", 1)} for m in current["matches"]]}
    (tmp_path / "raw" / "PD_2025.json").write_text(json.dumps(previous), encoding="utf-8")
    assert _run(tmp_path) == 0
    assert not any(t["short"].startswith("OLD") for t in _read(tmp_path, "params.json")["teams"].values())


def test_unmappable_scorer_becomes_a_note(tmp_path):
    write_demo_raw(tmp_path / "raw")
    wiki = tmp_path / "raw" / "wiki_scorers.txt"
    text = wiki.read_text(encoding="utf-8")
    wiki.write_text(text.replace("|Osasuna", "|Atlantis United", 1), encoding="utf-8")
    assert _run(tmp_path) == 0
    notes = _read(tmp_path, "meta.json")["notes"]
    assert any("Atlantis United" in n and "skipped" in n for n in notes)


def test_next_barca_matches(tmp_path):
    write_demo_raw(tmp_path / "raw")
    assert _run(tmp_path) == 0
    upcoming = _read(tmp_path, "next.json")["matches"]
    assert 1 <= len(upcoming) <= 3
    assert [m["date"] for m in upcoming] == sorted(m["date"] for m in upcoming)
    for m in upcoming:
        assert "FC Barcelona" in (m["home"], m["away"]) and m["competition"] in ("PD", "CL")
        assert m["p_home"] + m["p_draw"] + m["p_away"] == pytest.approx(1, abs=1e-3)


def test_history_and_backtest_files(tmp_path):
    write_demo_raw(tmp_path / "raw")
    assert _run(tmp_path) == 0 and _run(tmp_path) == 0
    points = _read(tmp_path, "history.json")["points"]
    assert [p["date"] for p in points] == ["2026-12-21"]
    assert points[0] == {k: v for k, v in _read(tmp_path, "titles.json").items()} | {"date": "2026-12-21"}
    bt = _read(tmp_path, "backtest.json")
    assert bt["n"] > 0 and bt["calibration"]
