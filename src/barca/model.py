"""Team strengths: a weighted, ridge-regularised Poisson regression on goals.

log λ_home = mu + home_adv + attack[home] - defence[away]
log λ_away = mu + attack[away] - defence[home]

Recent matches weigh more (exponential decay with a half-life in days) and the ridge
penalty pulls teams with few matches towards average. Champions League matches link
the domestic leagues, so one fit covers every competition.
"""

import math
from datetime import date

import numpy as np
from scipy.optimize import minimize

from barca.footballdata import Match
from barca.poisson import expected_goals, outcome_probs


def _is_neutral(m: Match) -> bool:
    return m.stage == "FINAL"


def fit(matches: list[Match], ref_date: date, half_life_days: float = 180.0, ridge: float = 5.0) -> dict:
    played = [m for m in matches if m.finished]
    teams = sorted({m.home for m in played} | {m.away for m in played})
    idx = {t: i for i, t in enumerate(teams)}
    n = len(teams)
    hi = np.array([idx[m.home] for m in played])
    ai = np.array([idx[m.away] for m in played])
    hg = np.array([m.home_goals for m in played], dtype=float)
    ag = np.array([m.away_goals for m in played], dtype=float)
    home_on = np.array([0.0 if _is_neutral(m) else 1.0 for m in played])
    age = np.array([max((ref_date - m.utc_date.date()).days, 0) for m in played], dtype=float)
    w = 0.5 ** (age / half_life_days)

    def objective(x):
        mu, home_adv, att, dfn = x[0], x[1], x[2:2 + n], x[2 + n:]
        lh = np.exp(mu + home_adv * home_on + att[hi] - dfn[ai])
        la = np.exp(mu + att[ai] - dfn[hi])
        nll = np.sum(w * (lh - hg * np.log(lh))) + np.sum(w * (la - ag * np.log(la)))
        nll += ridge * (att @ att + dfn @ dfn)
        rh, ra = w * (lh - hg), w * (la - ag)  # d nll / d log λ
        grad = np.empty_like(x)
        grad[0] = rh.sum() + ra.sum()
        grad[1] = (rh * home_on).sum()
        grad[2:2 + n] = np.bincount(hi, rh, n) + np.bincount(ai, ra, n) + 2 * ridge * att
        grad[2 + n:] = -np.bincount(ai, rh, n) - np.bincount(hi, ra, n) + 2 * ridge * dfn
        return nll, grad

    x = minimize(objective, np.zeros(2 + 2 * n), jac=True, method="L-BFGS-B").x
    att, dfn = x[2:2 + n], x[2 + n:]
    # shortcut: teams with no data (lower divisions in the Copa) get the 10th-percentile strength; upgrade with their league data if ever available
    return {
        "mu": float(x[0]),
        "home_adv": float(x[1]),
        "default_team": {"attack": float(np.percentile(att, 10)), "defence": float(np.percentile(dfn, 10))},
        "teams": {t: {"attack": float(att[i]), "defence": float(dfn[i])} for t, i in idx.items()},
    }


def holdout_logloss(matches: list[Match], cutoff: date, half_life_days: float, ridge: float) -> float:
    """Fit on matches before cutoff, return mean log-loss of win/draw/loss on finished matches after it."""
    train = [m for m in matches if m.finished and m.utc_date.date() < cutoff]
    test = [m for m in matches if m.finished and m.utc_date.date() >= cutoff]
    params = fit(train, cutoff, half_life_days, ridge)
    losses = []
    for m in test:
        h, d, a = outcome_probs(*expected_goals(params, m.home, m.away, _is_neutral(m)))
        p = h if m.home_goals > m.away_goals else d if m.home_goals == m.away_goals else a
        losses.append(-math.log(p))
    return float(np.mean(losses))
