# Barça by the Numbers

[![Daily update](https://github.com/laionrodrigues/barca-em-numeros/actions/workflows/update.yml/badge.svg)](https://github.com/laionrodrigues/barca-em-numeros/actions/workflows/update.yml)

[Leia em português](README.pt-BR.md)

![The page: Barça's title chances](docs/screenshot.jpg)

Season forecasts for FC Barcelona, 2026-27. The page has these parts:
- **Match predictor:** pick Barça's opponent from any of the 8 competitions and get win, draw and loss chances and the most likely scores, computed instantly in the browser.
- **Title chances:** Barça's chances in La Liga, the Champions League, the Copa del Rey and the Supercopa, plus the chance of winning at least one of them.
- **How the chances changed:** Barça's title chances over the season, one point a day, with weekly points rebuilt from the past.
- **Next matches:** Barça's next three fixtures with win, draw and loss chances.
- **Is the model right?** A walk-forward test on 3,000+ past matches: log-loss against a naive guess, and a calibration chart.
- **Top-scorer race:** projected goals for La Liga's top scorers and each player's chance of finishing top scorer (the Pichichi).

**Live page:** https://laionrodrigues.github.io/barca-em-numeros/

The data refreshes every day through GitHub Actions. This is an unofficial fan project, not affiliated with FC Barcelona.

## How it works

**Team strength.** Each team has an attack rating and a defence rating. Goals are modelled as Poisson-distributed:

```
goals of A against B ~ Poisson(exp(mu + home_adv + attack_A - defence_B))
```

The ratings are fitted by maximum likelihood on every match of this season (and last season's, when available) in 8 competitions: La Liga, Premier League, Bundesliga, Serie A, Ligue 1, Eredivisie, Primeira Liga and the Champions League.
- **Recent matches count more.** The fit uses exponential decay with a half-life in days.
- **Sparse data is damped.** A ridge penalty pulls teams with few matches towards average.
- **Leagues are linked.** Champions League matches connect the domestic leagues, so a Spanish side can be compared with an English one.

Code: `src/barca/model.py`.

**Match predictor.** The two teams' ratings give the expected goals for each side. The Poisson distribution turns those into the probability of every scoreline from 0-0 to 10-10, and summing the scorelines gives win, draw and loss chances. The same maths runs in Python (`src/barca/poisson.py`) and in the browser (`site/js/poisson.js`). A shared test file keeps the two identical to 12 decimal places.

**La Liga.** Monte Carlo simulation (`src/barca/league.py`). Every remaining fixture is played 10,000 times with scores drawn from the match model. Each team's chance of finishing champion, top 4 or relegated is the share of simulated seasons in which it happens.

**Champions League.** `src/barca/champions.py` finishes the 36-team league phase, then plays the knockout bracket:
- the playoff and the round of 16 are seeded by table bands;
- every tie is two legs, except the final at a neutral venue;
- once the knockout fixtures are in the data, the real ties and scores are used (aggregate, extra time and shoot-outs included), and only what is left is simulated.

**Copa del Rey and Supercopa.** The free data plan does not cover them, so `src/barca/wikicups.py` reads the match boxes on their Wikipedia pages every day: the current round, the results so far and each side's division. `data/cups.json` only says which page to read and the format of each round. Code: `src/barca/cups.py`.

**Top scorers.** For each player in the La Liga scorers table, goals per club match so far are projected over the club's remaining matches with Poisson noise. Code: `src/barca/scorers.py`.

**At least one trophy.** This is `1 - Π(1 - p)`, which assumes the competitions are independent.

**Is the model right?** `src/barca/backtest.py` walks forward a week at a time from October 2025: fit only on the matches before that week, predict the week's matches in all 8 competitions, then compare with what happened. Over 3,252 matches the log-loss is 0.997 against 1.072 for a guess that always gives the same home/draw/away chances, the most likely result happens 52% of the time, and the predictions are well calibrated (when the model says 25%, it happens 25% of the time).

**History.** Every daily build adds a point to `site/data/history.json`. `python -m barca.history` rebuilt the earlier weeks for La Liga and the Champions League, each from what was known that day (`src/barca/history.py`).

## Data sources

- [football-data.org](https://www.football-data.org/) (free plan): results and fixtures for the 8 competitions above.
- [Wikipedia](https://en.wikipedia.org/wiki/2026%E2%80%9327_La_Liga) (CC BY-SA): the La Liga top-scorers table.
- `data/cups.json`: which Wikipedia page holds each cup, and the format of its rounds.

## Run it locally

You need Python 3.13+ and Node 18+ (Node is used only for the JS tests).

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[test]"      # Windows; on macOS/Linux use .venv/bin/python
```

On Windows, if the project sits in a very deep folder, create the venv somewhere with a short path: scipy's files exceed the 260-character path limit.

**Real data.** Create a free key at football-data.org and put it in a `.env` file at the project root. The `.env` file is git-ignored.

```
FOOTBALL_DATA_TOKEN=your-key-here
```

Then build the data and serve the page:

```bash
python -m barca.build                         # fetches data, writes site/data/*.json (~1-2 min: rate limit)
python -m http.server 8000 -d site            # open http://localhost:8000
```

**Without a key.** Generate synthetic demo data and build from it:

```bash
python -c "from pathlib import Path; from tests.synth import write_demo_raw; write_demo_raw(Path('data/raw'))"
python -m barca.build --offline
```

## Tests

```bash
python -m pytest
node --test "tests/js/*.test.mjs"
```

## Limitations

Each one is marked in the code with a `shortcut:` comment.
- No injuries, line-ups, minutes played or transfers.
- La Liga ties are broken on points, goal difference and goals scored. Head-to-head is not modelled.
- A level knockout tie goes to extra time (a third of a match), then to a 50/50 penalty shoot-out.
- Until the Champions League draw, the knockout bracket is approximated from the table bands. From the round of 16 on, later rounds are drawn at random instead of following UEFA's fixed bracket.
- Teams with no data (lower divisions in the Copa) get a weak default rating.
- Top-scorer projections ignore players outside the Wikipedia table.
- "At least one trophy" assumes the competitions are independent.

## What I learned

- **Measure the model, not just the output.** The walk-forward backtest and the calibration chart answer the question a reader actually has: can I trust these numbers?
- **Simulation makes hard questions easy.** Title odds, top-4 chances and knockout paths are all the same trick: play the rest of the season 10,000 times and count.
- **Real data is messy.** Extra-time goals hidden inside "full time" scores, club names that differ between sources, a free API with no domestic cups: each needed its own small, tested fix.
- **Automation needs guard rails.** The daily job keeps the last good data when a source fails, shows a banner instead of breaking, and never overwrites a commit someone pushed meanwhile.

## Project layout

```
src/barca/     models, simulations and the daily build
site/          the static page (HTML, CSS, plain JS); site/data holds the generated JSON
data/cups.json cup pages and round formats
tests/         pytest suite, JS tests, fixtures and synthetic data
.github/       daily update and GitHub Pages deploy
```
