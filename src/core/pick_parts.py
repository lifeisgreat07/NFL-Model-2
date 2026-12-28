"""A pick broken into its parts (Stage 119 item 61).

Model A and Model B are logistic regressions on standardised features
(`src.core.day_backtest.estimator`): the log-odds of a home win are

    intercept + sum over features of  weight * (value - mean) / spread

with the mean and spread of the rows the model was fitted on. So a pick
splits exactly into a starting point -- the intercept, the log-odds of a
game whose every feature is at its training average, which is home ice or
home court -- and one term per feature, saying how far that feature moved
this game from there. The terms add up, in log-odds, to the probability the
pick saved; `check` holds that to rounding.

The page shows each term as the chance it alone would give from the
starting point (`alone`), which is how a reader thinks about one reason;
those do not add up, and the page says so.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

import pandas as pd

DIGITS = 4


def _sigmoid(z: float) -> float:
    return 1 / (1 + math.exp(-z))


def parts(model: Any, x: pd.DataFrame) -> dict[str, Any] | None:
    """The starting point and each feature's term, in log-odds, for the one
    row of `x`, from a fitted StandardScaler + LogisticRegression pipeline;
    None for any other model, which a pick then simply goes without (the
    parts explain a pick, they never stop one being saved)."""
    if len(x) != 1:
        raise ValueError(f'parts are for one game at a time, got {len(x)} rows')
    steps = getattr(model, 'steps', None)
    if not steps or not hasattr(steps[0][1], 'scale_') or not hasattr(steps[-1][1], 'coef_'):
        return None
    scaler, logistic = steps[0][1], steps[-1][1]
    columns = list(x.columns)
    if list(getattr(scaler, 'feature_names_in_', columns)) != columns:
        raise ValueError(f'columns {columns} are not the ones the model was fitted on')
    z = (x.to_numpy(dtype=float)[0] - scaler.mean_) / scaler.scale_
    weights = logistic.coef_[0]
    terms = {col: round(float(w * v), DIGITS) for col, w, v in zip(columns, weights, z)}
    return {'base': round(float(logistic.intercept_[0]), DIGITS), 'terms': terms}


def total(p: Mapping[str, Any]) -> float:
    """The probability the parts add up to."""
    return _sigmoid(p['base'] + sum(p['terms'].values()))


def alone(p: Mapping[str, Any]) -> dict[str, float]:
    """Each term's home chance on its own from the starting point, and the starting point's, in percent."""
    out = {'base': round(100 * _sigmoid(p['base']), 1)}
    out.update({k: round(100 * _sigmoid(p['base'] + t), 1) for k, t in p['terms'].items()})
    return out


def check(p: Mapping[str, Any], prob: float, tolerance: float = 5e-3) -> None:
    """Raise if the parts do not add up to the saved probability (within rounding)."""
    got = total(p)
    if abs(got - prob) > tolerance:
        raise ValueError(f'the parts add up to {got:.4f}, the pick says {prob:.4f}')
