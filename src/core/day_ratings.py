"""The day sports' rating fit (Stage 87 item 2).

One copy for both day sports; src/sports/nhl/ratings.py and src/sports/nba/ratings.py re-export
these names, and tests/test_core_python.py fails if a copy comes back.

`ridge_ratings` fits one day from scratch. Walking every game day of a history that way rebuilds the fit over every
earlier game each day, so the work grows with the square of the history; `RollingFit` and `carried` (Stage 117
item 32) give the same fit in one pass, the way `availability_table` already carries minutes."""
from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from typing import Protocol

import numpy as np
import numpy.typing as npt
import pandas as pd


def weights(days: pd.Series, day: pd.Timestamp, half_life: float) -> npt.NDArray[np.float64]:
    age = (day - days).dt.days.to_numpy(dtype=float)
    out: npt.NDArray[np.float64] = np.power(0.5, age / half_life)
    return out


def ridge_ratings(train: pd.DataFrame, value: str, w: npt.NDArray[np.float64],
                  alpha: float) -> tuple[float, dict[str, float]]:
    """(home edge, rating per team) from a weighted ridge fit of
    `value = edge + r[home] - r[away]`, penalising the ratings only."""
    teams = sorted(set(train['home']) | set(train['away']))
    idx = {t: i + 1 for i, t in enumerate(teams)}
    n, k = len(train), len(teams) + 1
    x = np.zeros((n, k))
    x[:, 0] = 1.0
    rows = np.arange(n)
    x[rows, train['home'].map(idx).to_numpy()] = 1.0
    x[rows, train['away'].map(idx).to_numpy()] = -1.0
    y = train[value].to_numpy(dtype=float)
    xtw = x.T * w
    penalty = np.full(k, alpha)
    penalty[0] = 0.0
    beta = np.linalg.solve(xtw @ x + np.diag(penalty), xtw @ y)
    return float(beta[0]), {t: float(beta[i]) for t, i in idx.items()}


def day_numbers(days: pd.Series) -> npt.NDArray[np.int64]:
    """Each day as a whole number of days, so that differences are the ages `weights` uses."""
    out: npt.NDArray[np.int64] = days.to_numpy(dtype='datetime64[D]').astype(np.int64)
    return out


class Carrier(Protocol):
    def load(self, rows: pd.DataFrame) -> None: ...
    def advance(self, day: int) -> None: ...
    def add(self, lo: int, hi: int) -> None: ...


class RollingFit:
    """The weighted sums behind `ridge_ratings`, carried from one game day to the next.

    A game played d days before `day` weighs 0.5^(d / H). Moving from one game day to a later one multiplies every
    weight by the same factor, so the sums X'WX and X'Wy of the fit before the earlier day, scaled by that factor and
    added to by the games in between, are the sums of the fit before the later one: the normal equations
    `ridge_ratings` builds, without rebuilding them over every earlier game. A team with no game yet has an empty
    row and column; it is given a penalty of 1 there so the system stays solvable, which leaves its rating at
    exactly zero and every other number as if it were not listed, and it is left out of the ratings returned."""

    def __init__(self, values: Sequence[str], half_life: float) -> None:
        self.values = list(values)
        self.half_life = half_life
        self.day: int | None = None

    def load(self, rows: pd.DataFrame) -> None:
        """The training rows, sorted by day; `add` takes them by position."""
        self.idx = {t: i + 1 for i, t in enumerate(sorted(set(rows['home']) | set(rows['away'])))}
        k = len(self.idx) + 1
        self.home = rows['home'].map(self.idx).to_numpy()
        self.away = rows['away'].map(self.idx).to_numpy()
        self.days = day_numbers(rows['day'])
        self.y = {v: rows[v].to_numpy(dtype=float) for v in self.values}
        self.xtwx = np.zeros((k, k))
        self.xtwy = {v: np.zeros(k) for v in self.values}
        self.present = np.zeros(k, dtype=bool)
        self.present[0] = True

    def advance(self, day: int) -> None:
        if self.day is not None:
            factor = 0.5 ** ((day - self.day) / self.half_life)
            self.xtwx *= factor
            for acc in self.xtwy.values():
                acc *= factor
        self.day = day

    def add(self, lo: int, hi: int) -> None:
        """Rows lo..hi-1, all played before the day last advanced to."""
        assert self.day is not None, 'advance before add'
        n = hi - lo
        x = np.zeros((n, len(self.idx) + 1))
        x[:, 0] = 1.0
        at = np.arange(n)
        x[at, self.home[lo:hi]] = 1.0
        x[at, self.away[lo:hi]] = -1.0
        self.present[self.home[lo:hi]] = True
        self.present[self.away[lo:hi]] = True
        w = np.power(0.5, (self.day - self.days[lo:hi]).astype(float) / self.half_life)
        xtw = x.T * w
        self.xtwx += xtw @ x
        for v, acc in self.xtwy.items():
            acc += xtw @ self.y[v][lo:hi]

    def ratings(self, value: str, alpha: float) -> tuple[float, dict[str, float]]:
        """(home edge, rating per team that has played), as `ridge_ratings` on the rows added so far."""
        penalty = np.where(self.present, alpha, 1.0)
        penalty[0] = 0.0
        beta = np.linalg.solve(self.xtwx + np.diag(penalty), self.xtwy[value])
        return float(beta[0]), {t: float(beta[i]) for t, i in self.idx.items() if self.present[i]}


def carried(rows: pd.DataFrame, days: Iterable[pd.Timestamp], carriers: Sequence[Carrier]
            ) -> Iterator[tuple[pd.Timestamp, int]]:
    """For each of `days`, ascending: every carrier advanced to it and given the rows of `rows` played before it
    that it has not had yet. Yields the day and how many rows played before it."""
    rows = rows.sort_values('day', kind='stable')
    for c in carriers:
        c.load(rows)
    stamps = day_numbers(rows['day'])
    start = 0
    for day in days:
        day = pd.Timestamp(day)
        n = int(day_numbers(pd.Series([day]))[0])
        end = int(np.searchsorted(stamps, n, side='left'))
        for c in carriers:
            c.advance(n)
        if end > start:
            for c in carriers:
                c.add(start, end)
            start = end
        yield day, end
