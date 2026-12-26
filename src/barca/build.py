"""Daily build: fetch data, fit the model, run every simulation and write site/data/*.json.

python -m barca.build [--offline] [--raw data/raw] [--out site/data] [--cups data/cups.json] [--sims N] [--today YYYY-MM-DD]

Each output is its own section. If a section fails, its previous file is left untouched and a
warning goes into meta.json, so the page keeps showing the last good data.
"""

import argparse
import json
import math
import os
import sys
from collections.abc import Mapping
from datetime import date, datetime, timezone
from pathlib import Path

from barca import BARCA
from barca.backtest import backtest
from barca.champions import champions_table
from barca.cups import knockout_odds
from barca.history import upsert
from barca.footballdata import COMPETITIONS, CURRENT_SEASON, FetchError, fetch_matches, parse_matches, team_short_names
from barca.league import simulate_league, table
from barca.model import fit
from barca.poisson import expected_goals, outcome_probs
from barca.scorers import fetch_scorers_section, match_club, parse_scorers, simulate_scorers
from barca.wikicups import cup_from_wikitext, fetch_wikitext

TOKEN_VAR = "FOOTBALL_DATA_TOKEN"
REQUIRED = ("PD", "CL")
TITLE_KEYS = ("laliga", "champions", "copa_del_rey", "supercopa")


def load_token(env: Mapping[str, str], dotenv: Path) -> str | None:
    if env.get(TOKEN_VAR):
        return env[TOKEN_VAR]
    if dotenv.is_file():
        for line in dotenv.read_text(encoding="utf-8").splitlines():
            key, _, value = line.partition("=")
            if key.strip() == TOKEN_VAR and value.strip():
                return value.strip().strip("\"'")
    return None


def _rounded(obj, digits=4):
    if isinstance(obj, float):
        return round(obj, digits)
    if isinstance(obj, dict):
        return {k: _rounded(v, digits) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_rounded(v, digits) for v in obj]
    return obj


def _write(out: Path, name: str, obj) -> None:
    (out / name).write_text(json.dumps(_rounded(obj), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _load_payloads(raw: Path, offline: bool, token: str | None, warnings: list[str]) -> dict[tuple[str, int], dict]:
    payloads = {}
    for code in COMPETITIONS:
        for season in (CURRENT_SEASON, CURRENT_SEASON - 1):
            path = raw / f"{code}_{season}.json"
            if offline:
                if path.is_file():
                    payloads[code, season] = json.loads(path.read_text(encoding="utf-8"))
                continue
            try:
                payloads[code, season] = fetch_matches(code, token, season)
            except FetchError as e:
                if season == CURRENT_SEASON and code in REQUIRED:
                    raise
                if season == CURRENT_SEASON:
                    warnings.append(f"{code} not updated, fitted without it: {e}")
                else:
                    print(f"note: previous season skipped: {e}")  # free tier may refuse it; not a data problem
                continue
            path.write_text(json.dumps(payloads[code, season], ensure_ascii=False), encoding="utf-8")
    for code in REQUIRED:
        if (code, CURRENT_SEASON) not in payloads:
            raise FetchError(f"no {code} {CURRENT_SEASON} data")
    return payloads


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--offline", action="store_true", help="read data/raw instead of calling the APIs")
    ap.add_argument("--raw", type=Path, default=Path("data/raw"))
    ap.add_argument("--out", type=Path, default=Path("site/data"))
    ap.add_argument("--cups", type=Path, default=Path("data/cups.json"))
    ap.add_argument("--sims", type=int, default=10_000)
    ap.add_argument("--today", type=date.fromisoformat, default=datetime.now(timezone.utc).date())
    args = ap.parse_args(argv)

    token = None if args.offline else load_token(os.environ, Path(".env"))
    if not args.offline and not token:
        print(f"error: set {TOKEN_VAR} (environment or .env) or use --offline", file=sys.stderr)
        return 2
    args.raw.mkdir(parents=True, exist_ok=True)
    if not args.offline:
        (args.raw / "DEMO").unlink(missing_ok=True)  # real data overwrites the synthetic files
    args.out.mkdir(parents=True, exist_ok=True)
    warnings: list[str] = []  # something failed: the page shows a banner
    notes: list[str] = []  # data-quality notes for the maintainer, not shown to visitors
    done: dict[str, object] = {}

    def section(name, fn):
        try:
            done[name] = fn()
        except Exception as e:  # any failure keeps the previous file; the reason goes to the page banner
            warnings.append(f"{name} failed: {e}")

    def matches():
        payloads = _load_payloads(args.raw, args.offline, token, warnings)
        everything, current, short = [], {}, {}
        # previous season first, so this season's short names overwrite last season's
        for (code, season), payload in sorted(payloads.items(), key=lambda kv: kv[0][1]):
            parsed, parse_notes = parse_matches(payload, code)
            everything += parsed
            short.update(team_short_names(payload))
            if season == CURRENT_SEASON:
                current[code] = parsed
                notes.extend(parse_notes)
        return everything, current, short

    section("matches", matches)
    if "matches" in done:
        everything, current, short = done["matches"]
        section("params", lambda: fit(everything, args.today))
        section("backtest", lambda: backtest(everything, date(CURRENT_SEASON - 1, 10, 1)))
    if "params" in done:
        params = done["params"]
        for name, t in params["teams"].items():
            t["short"] = short.get(name, name)
            t["competitions"] = sorted(code for code, ms in current.items() if any(name in (m.home, m.away) for m in ms))
        pd = current["PD"]
        section("cups file", lambda: json.loads(args.cups.read_text(encoding="utf-8")))
        cups = done.get("cups file", {})

        def league():
            res = simulate_league(pd, params, args.sims)
            for row in res["teams"]:
                row["short"] = short.get(row["name"], row["name"])
            return res

        def cup_odds():
            out = {}
            for key in ("copa_del_rey", "supercopa"):
                wiki = args.raw / f"wiki_{key}.txt"
                if not args.offline:
                    wiki.write_text(fetch_wikitext(cups[key]["page"]), encoding="utf-8")
                cup = cup_from_wikitext(wiki.read_text(encoding="utf-8"), cups[key], sorted(table(pd)))
                out[key] = knockout_odds(cup, params, args.sims)
            return out

        def scorers():
            wiki = args.raw / "wiki_scorers.txt"
            if not args.offline:
                wiki.write_text(fetch_scorers_section(), encoding="utf-8")
            pd_teams = sorted(table(pd))
            rows = []
            for s in parse_scorers(wiki.read_text(encoding="utf-8")):
                try:
                    rows.append({**s, "team": match_club(s["club"], pd_teams)})
                except ValueError as e:
                    notes.append(f"scorers: {s['player']} skipped: {e}")
            standings = table(pd)
            remaining = {t: sum(1 for m in pd if not m.finished and t in (m.home, m.away)) for t in pd_teams}
            return {"players": simulate_scorers(rows, {t: standings[t]["played"] for t in pd_teams}, remaining, args.sims)}

        section("league", league)
        section("champions", lambda: champions_table(current.get("CL", []), params, args.sims))
        if cups:  # an unreadable file is already a "cups file" warning
            section("cups", cup_odds)
        section("scorers", scorers)

        def upcoming():
            mine = sorted((m for code, ms in current.items() for m in ms
                           if not m.finished and BARCA in (m.home, m.away)), key=lambda m: m.utc_date)[:3]
            rows = []
            for m in mine:
                ph, pd_, pa = outcome_probs(*expected_goals(params, m.home, m.away, m.stage == "FINAL"))
                rows.append({"date": m.utc_date.isoformat(), "competition": m.competition, "home": m.home, "away": m.away,
                             "p_home": ph, "p_draw": pd_, "p_away": pa})
            return {"matches": rows}

        section("next", upcoming)

    titles_path = args.out / "titles.json"
    odds = json.loads(titles_path.read_text(encoding="utf-8")) if titles_path.is_file() else {}
    if "league" in done:
        odds["laliga"] = next((r["p_title"] for r in done["league"]["teams"] if r["name"] == BARCA), 0.0)
    if "champions" in done:
        odds["champions"] = done["champions"]["p_win"].get(BARCA, 0.0)
    if "cups" in done:
        for key in ("copa_del_rey", "supercopa"):
            odds[key] = next((r["p_win"] for r in done["cups"][key]["teams"] if r["name"] == BARCA), 0.0)
    if all(k in odds for k in TITLE_KEYS):  # a failed input keeps its previous value; the others still update
        odds["at_least_one"] = 1 - math.prod(1 - odds[k] for k in TITLE_KEYS)
        _write(args.out, "titles.json", {k: odds[k] for k in (*TITLE_KEYS, "at_least_one")})
        history_path = args.out / "history.json"
        history = json.loads(history_path.read_text(encoding="utf-8"))["points"] if history_path.is_file() else []
        point = {"date": args.today.isoformat(), **{k: odds[k] for k in (*TITLE_KEYS, "at_least_one")}}
        _write(args.out, "history.json", {"points": upsert(history, point)})

    for name, filename in (("params", "params.json"), ("league", "league.json"), ("scorers", "scorers.json"), ("cups", "cups.json"),
                           ("next", "next.json"), ("backtest", "backtest.json")):
        if name in done:
            _write(args.out, filename, done[name])
    if "champions" in done:
        _write(args.out, "champions.json", {k: done["champions"][k] for k in ("teams", "stage", "ties")})

    meta_path = args.out / "meta.json"
    previous = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
    data_through = previous.get("data_through")
    if "matches" in done:
        finished = [m.utc_date.date() for ms in done["matches"][1].values() for m in ms if m.finished]
        data_through = max(finished).isoformat() if finished else data_through
    cups_updated = args.today.isoformat() if "cups" in done else previous.get("cups_updated")
    _write(args.out, "meta.json", {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                   "data_through": data_through, "cups_updated": cups_updated, "warnings": warnings, "notes": notes,
                                   "demo": args.offline and (args.raw / "DEMO").is_file()})
    for w in warnings:
        print(f"warning: {w}")
    for n in notes:
        print(f"note: {n}")
    return 0 if (args.out / "params.json").is_file() else 1


if __name__ == "__main__":
    sys.exit(main())
