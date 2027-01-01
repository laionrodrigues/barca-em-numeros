"""Does the model work? Walk forward week by week: fit on the past, predict the week, compare with what happened."""

import math
from datetime import date, timedelta

import numpy as np

from barca.footballdata import Match
from barca.model import _is_neutral, fit
from barca.poisson import expected_goals, outcome_probs

BINS = 10


def _outcome(m: Match) -> int:
    return 0 if m.home_goals > m.away_goals else 1 if m.home_goals == m.away_goals else 2


def backtest(matches: list[Match], start: date, step_days: int = 7) -> dict:
    """Log-loss and calibration of win/draw/loss predictions made before each match, from `start` on.

    The naive guess gives every match the home/draw/away frequencies of the matches before it.
    """
    played = sorted((m for m in matches if m.finished), key=lambda m: m.utc_date)
    preds, naive, outcomes = [], [], []
    cutoff = start
    end = played[-1].utc_date.date() if played else start
    while cutoff <= end:
        train = [m for m in played if m.utc_date.date() < cutoff]
        week = [m for m in played if cutoff <= m.utc_date.date() < cutoff + timedelta(days=step_days)]
        if train and week:
            params = fit(train, cutoff)
            freq = np.bincount([_outcome(m) for m in train], minlength=3) / len(train)
            for m in week:
                preds.append(outcome_probs(*expected_goals(params, m.home, m.away, _is_neutral(m))))
                naive.append(freq)
                outcomes.append(_outcome(m))
        cutoff += timedelta(days=step_days)
    if not preds:
        raise ValueError(f"no finished matches to score after {start}")
    p, q, y = np.array(preds), np.array(naive), np.array(outcomes)
    rows = np.arange(len(y))
    # every (match, outcome) pair is one forecast: was the outcome that happened given probability p?
    flat_p, flat_hit = p.ravel(), (np.arange(3) == y[:, None]).ravel()
    idx = np.minimum((flat_p * BINS).astype(int), BINS - 1)
    calibration = [{"p": float(flat_p[idx == b].mean()), "freq": float(flat_hit[idx == b].mean()), "n": int((idx == b).sum())}
                   for b in range(BINS) if (idx == b).any()]
    return {"from": start.isoformat(), "to": end.isoformat(), "n": len(y),
            "log_loss": float(-np.log(p[rows, y]).mean()), "baseline_log_loss": float(-np.log(q[rows, y]).mean()),
            "accuracy": float((p.argmax(1) == y).mean()), "calibration": calibration}
