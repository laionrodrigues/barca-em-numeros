import json
import math
from pathlib import Path

import pytest

from barca.poisson import expected_goals, outcome_probs, score_matrix, top_scores

PARAMS = {"mu": 0.1, "home_adv": 0.25, "default_team": {"attack": -0.4, "defence": -0.4},
          "teams": {"A": {"attack": 0.5, "defence": 0.3}, "B": {"attack": -0.2, "defence": -0.1}}}


def test_expected_goals_formula():
    lh, la = expected_goals(PARAMS, "A", "B")
    assert lh == pytest.approx(math.exp(0.1 + 0.25 + 0.5 + 0.1))
    assert la == pytest.approx(math.exp(0.1 - 0.2 - 0.3))


def test_neutral_drops_home_advantage():
    assert expected_goals(PARAMS, "A", "B", neutral=True)[0] == pytest.approx(math.exp(0.1 + 0.5 + 0.1))


def test_unknown_team_uses_default():
    with_default = {**PARAMS, "teams": {**PARAMS["teams"], "Nobody": PARAMS["default_team"]}}
    assert expected_goals(PARAMS, "A", "Nobody") == expected_goals(with_default, "A", "Nobody")


def test_matrix_sums_to_one():
    assert score_matrix(1.4, 1.1).sum() == pytest.approx(1.0, abs=1e-12)


def test_stronger_team_is_favourite():
    h, d, a = outcome_probs(2.0, 0.8)
    assert h > a
    assert h + d + a == pytest.approx(1.0)


def test_top_scores():
    s = top_scores(1.4, 1.1)
    assert len(s) == 5
    assert s[0][:2] == (1, 1)
    probs = [p for *_, p in s]
    assert probs == sorted(probs, reverse=True)


def test_cases_file_matches_python():
    data = json.loads(Path("tests/cases/match_cases.json").read_text(encoding="utf-8"))
    for c in data["cases"]:
        lam = expected_goals(data["params"], c["home"], c["away"], c["neutral"])
        assert outcome_probs(*lam) == pytest.approx(tuple(c["outcome"]), abs=1e-12)
        got = top_scores(*lam)
        assert len(got) == len(c["top"])
        for g, e in zip(got, c["top"]):
            assert list(g) == pytest.approx(e, abs=1e-12)
