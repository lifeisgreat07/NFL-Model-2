"""Model A's three features, built walk-forward (Stage 56, as registered).

`experiments/nhl/stage56/registry.json` fixes what is computed here:

- **goal_matchup** and **shot_matchup**: before each game day, a weighted
  ridge regression of every earlier game's margin on team indicators with a
  home term, `margin = home_edge + rating[home] - rating[away]`. The weight
  of a game played `d` days earlier is 0.5^(d / H). The ridge strength is 1.0
  on the team terms only. The goal margin leaves out a shootout's deciding
  goal, so a shootout game's margin is 0; the shot margin is shots on goal.
- **goalie_matchup**: each goalie's recency-weighted goals saved above the
  league's rate on the shots he faced, divided by (his weighted shots + K).
  The league rate comes from the same weighted earlier games. A goalie with
  no earlier shots has a rating of 0. `goalie_terms` keeps the numerator and
  the weighted shots apart, so each K in the grid costs nothing extra.

Ratings follow the franchise's roster (`FRANCHISE`): Atlanta's games count
as Winnipeg's, Phoenix's and Arizona's as Utah's.

Every feature for a game day uses only games that ended before that day,
which `features` checks rather than trusts: the rows each day's carried
ratings hold are the rows dated before that day and nothing else
(`src/core/day_ratings.py`, `carried`).
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd

from src.core.day_ratings import RollingFit, carried, day_numbers
from src.core.day_ratings import ridge_ratings as ridge_ratings
from src.core.day_ratings import weights as weights

#: Older club -> the current club whose history it is (the registration's
#: team identity). Vegas and Seattle need no entry: they start with none.
FRANCHISE = {'ATL': 'WPG', 'PHX': 'UTA', 'ARI': 'UTA'}

RIDGE = 1.0


def franchise(abbr: str) -> str:
    return FRANCHISE.get(abbr, abbr)


def prepare(games: pd.DataFrame) -> pd.DataFrame:
    """The box-score history with franchises mapped, dates parsed and the
    two margins added. Expects `src/sports/nhl/history.py`'s columns."""
    g = games.copy()
    g['home'] = g['home'].map(franchise)
    g['away'] = g['away'].map(franchise)
    g['day'] = pd.to_datetime(g['game_date'])
    margin = g['home_score'] - g['away_score']
    g['goal_margin'] = np.where(g['last_period'] == 'SO', 0, margin)
    g['shot_margin'] = g['home_sog'] - g['away_sog']
    g['home_win'] = (g['home_score'] > g['away_score']).astype(int)
    return g.sort_values(['day', 'game_id'], kind='stable').reset_index(drop=True)


def goalie_terms(train: pd.DataFrame, w: npt.NDArray[np.float64]) -> pd.DataFrame:
    """Per goalie: weighted goals saved above the league rate (`saved`) and
    weighted shots faced (`shots`). rating = saved / (shots + K)."""
    sa = np.concatenate([train['home_goalie_sa'].to_numpy(float), train['away_goalie_sa'].to_numpy(float)])
    ga = np.concatenate([train['home_goalie_ga'].to_numpy(float), train['away_goalie_ga'].to_numpy(float)])
    ww = np.concatenate([w, w])
    ids = np.concatenate([train['home_goalie_id'].to_numpy(), train['away_goalie_id'].to_numpy()])
    shots_w = (ww * sa).sum()
    league = (ww * ga).sum() / shots_w if shots_w else 0.0
    frame = pd.DataFrame({'goalie': ids, 'saved': ww * (league * sa - ga), 'shots': ww * sa})
    return frame.groupby('goalie')[['saved', 'shots']].sum()


class RollingGoalies:
    """`goalie_terms` carried from one game day to the next (Stage 117 item 32): each goalie's weighted shots faced
    and goals allowed, and the league's, decayed by 0.5^(days / H) between days as `RollingFit`'s sums are. As in
    `goalie_terms`, a start with no goalie id counts toward the league rate only."""

    def __init__(self, half_life: float) -> None:
        self.half_life = half_life
        self.day: int | None = None

    def load(self, rows: pd.DataFrame) -> None:
        n = len(rows)
        ids = np.concatenate([rows['home_goalie_id'].to_numpy(), rows['away_goalie_id'].to_numpy()])
        known = ~pd.isna(ids)
        self.goalies = list(dict.fromkeys(ids[known]))
        at = {g: i for i, g in enumerate(self.goalies)}
        slot = np.full(2 * n, -1)
        slot[known] = [at[g] for g in ids[known]]
        self.slot = slot.reshape(2, n)
        self.sa_in = np.vstack([rows['home_goalie_sa'].to_numpy(float), rows['away_goalie_sa'].to_numpy(float)])
        self.ga_in = np.vstack([rows['home_goalie_ga'].to_numpy(float), rows['away_goalie_ga'].to_numpy(float)])
        self.days = day_numbers(rows['day'])
        self.sa = np.zeros(len(self.goalies))
        self.ga = np.zeros(len(self.goalies))
        self.seen = np.zeros(len(self.goalies), dtype=bool)
        self.league_sa = 0.0
        self.league_ga = 0.0

    def advance(self, day: int) -> None:
        if self.day is not None:
            factor = 0.5 ** ((day - self.day) / self.half_life)
            self.sa *= factor
            self.ga *= factor
            self.league_sa *= factor
            self.league_ga *= factor
        self.day = day

    def add(self, lo: int, hi: int) -> None:
        assert self.day is not None, 'advance before add'
        w = np.power(0.5, (self.day - self.days[lo:hi]).astype(float) / self.half_life)
        for side in (0, 1):
            sa, ga, slot = self.sa_in[side, lo:hi], self.ga_in[side, lo:hi], self.slot[side, lo:hi]
            self.league_sa += float((w * sa).sum())
            self.league_ga += float((w * ga).sum())
            known = slot >= 0
            np.add.at(self.sa, slot[known], np.nan_to_num(w[known] * sa[known]))
            np.add.at(self.ga, slot[known], np.nan_to_num(w[known] * ga[known]))
            self.seen[slot[known]] = True

    def terms(self) -> pd.DataFrame:
        """What `goalie_terms` returns on the rows added so far."""
        league = self.league_ga / self.league_sa if self.league_sa else 0.0
        seen = self.seen
        return pd.DataFrame({'saved': league * self.sa[seen] - self.ga[seen], 'shots': self.sa[seen]},
                            index=[g for g, s in zip(self.goalies, seen) if s])


def goalie_rating(terms: pd.DataFrame, goalie: object, k: float) -> float:
    if goalie not in terms.index:
        return 0.0
    row = terms.loc[goalie]
    return float(row['saved'] / (row['shots'] + k))


@dataclass(frozen=True)
class DayRatings:
    """Every rating as it stood before one game day."""
    goal: dict[str, float]
    shot: dict[str, float]
    goalies: pd.DataFrame

    def matchup(self, home: str, away: str, home_goalie: object, away_goalie: object,
                ks: Iterable[float]) -> dict[str, float]:
        """Model A's features for one game: home minus away, each team by its
        franchise (`franchise`), each goalie by his league player id."""
        home, away = franchise(home), franchise(away)
        row = {'goal_matchup': self.goal.get(home, 0.0) - self.goal.get(away, 0.0),
               'shot_matchup': self.shot.get(home, 0.0) - self.shot.get(away, 0.0)}
        for k in ks:
            row[f'goalie_matchup_{k:g}'] = (goalie_rating(self.goalies, home_goalie, k)
                                            - goalie_rating(self.goalies, away_goalie, k))
        return row


def day_ratings(train: pd.DataFrame, day: pd.Timestamp, half_life: float) -> DayRatings:
    """The ratings before `day`, from `train` (games that ended before it)."""
    w = weights(train['day'], day, half_life)
    _, goal = ridge_ratings(train, 'goal_margin', w, RIDGE)
    _, shot = ridge_ratings(train, 'shot_margin', w, RIDGE)
    return DayRatings(goal, shot, goalie_terms(train, w))


def _by_day(games: pd.DataFrame) -> dict[pd.Timestamp, list[Any]]:
    """Each day's games as rows, in the order `games` lists them."""
    out: dict[pd.Timestamp, list[Any]] = {}
    for g in games.itertuples():
        out.setdefault(pd.Timestamp(g.day), []).append(g)
    return out


def features(games: pd.DataFrame, half_life: float, ks: Iterable[float],
             first_day: str | None = None, train: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per game from `first_day` on: goal_matchup, shot_matchup and
    goalie_matchup_<K> for each K, each built only from games on earlier
    days. `games` is `prepare`d. `train`, when given, is the rows the ratings
    are fitted on in place of `games` (v2 leaves some box scores out).

    The ratings are `day_ratings`' for each day, carried from one day to the
    next (Stage 117 item 32) rather than refitted over every earlier game."""
    ks = list(ks)
    days = sorted(games['day'].unique())
    if first_day is not None:
        days = [d for d in days if d >= pd.Timestamp(first_day)]
    fit = RollingFit(['goal_margin', 'shot_margin'], half_life)
    goalies = RollingGoalies(half_life)
    on_day = _by_day(games)
    out = []
    for day, played in carried(games if train is None else train, days, [fit, goalies]):
        if played < 100:
            continue
        rated = DayRatings(fit.ratings('goal_margin', RIDGE)[1], fit.ratings('shot_margin', RIDGE)[1], goalies.terms())
        for g in on_day[day]:
            row: dict[str, object] = {'game_id': g.game_id, 'day': day, 'season': g.season,
                                      'game_type': g.game_type, 'home': g.home, 'away': g.away,
                                      'home_win': g.home_win}
            row.update(rated.matchup(g.home, g.away, g.home_goalie_id, g.away_goalie_id, ks))
            out.append(row)
    return pd.DataFrame(out)
