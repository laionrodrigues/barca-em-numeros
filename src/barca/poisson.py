"""Independent-Poisson match model: expected goals -> scoreline and outcome probabilities.

site/js/poisson.js mirrors this file; tests/cases/match_cases.json keeps them in sync.
"""

import math

import numpy as np
from scipy.stats import poisson


def expected_goals(params: dict, home: str, away: str, neutral: bool = False) -> tuple[float, float]:
    """Expected goals for each side. Teams missing from params use params["default_team"]."""
    h = params["teams"].get(home, params["default_team"])
    a = params["teams"].get(away, params["default_team"])
    adv = 0.0 if neutral else params["home_adv"]
    lam_home = math.exp(params["mu"] + adv + h["attack"] - a["defence"])
    lam_away = math.exp(params["mu"] + a["attack"] - h["defence"])
    return lam_home, lam_away


def score_matrix(lam_home: float, lam_away: float, max_goals: int = 10) -> np.ndarray:
    """P(home scores h, away scores a) as m[h, a], truncated at max_goals and renormalised."""
    goals = np.arange(max_goals + 1)
    m = np.outer(poisson.pmf(goals, lam_home), poisson.pmf(goals, lam_away))
    return m / m.sum()


def outcome_probs(lam_home: float, lam_away: float) -> tuple[float, float, float]:
    """(home win, draw, away win)."""
    m = score_matrix(lam_home, lam_away)
    return float(np.tril(m, -1).sum()), float(np.trace(m)), float(np.triu(m, 1).sum())


def top_scores(lam_home: float, lam_away: float, k: int = 5) -> list[tuple[int, int, float]]:
    """The k most likely scorelines; ties broken by home goals, then away goals (same order as the JS)."""
    m = score_matrix(lam_home, lam_away)
    cells = [(h, a, float(m[h, a])) for h in range(m.shape[0]) for a in range(m.shape[1])]
    cells.sort(key=lambda c: (-c[2], c[0], c[1]))
    return cells[:k]
