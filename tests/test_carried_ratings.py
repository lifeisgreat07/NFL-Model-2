"""Stage 117 item 32: the day sports' ratings carried from one game day to the next are the ratings refitted from
scratch each day.

`features` used to rebuild each day's ridge fit (and the NHL's goalie terms) over every earlier game. It now carries
the weighted sums forward (src/core/day_ratings.py `RollingFit`, src/sports/nhl/ratings.py `RollingGoalies`). These
tests hold the carried numbers to the from-scratch ones, `day_ratings` on each day, on histories built to have the
awkward parts: a team that joins part way, gaps of different lengths between game days, a start with no goalie id,
a first rated day after the first game, and (v2) training rows that leave some games out.

Run with: pytest tests/test_carried_ratings.py -v
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.core import day_ratings
from src.sports.nba import ratings as nba
from src.sports.nhl import ratings as nhl
from src.sports.nhl import v2

TOL = 1e-9


def nhl_history(days: int = 140, seed: int = 11) -> pd.DataFrame:
    """Two or three games on most days, none on some; SEA only from day 60; some starts with no goalie id."""
    rng = np.random.default_rng(seed)
    rows, gid, day = [], 0, pd.Timestamp('2021-10-01')
    for d in range(days):
        day += pd.Timedelta(days=int(rng.choice([1, 1, 2, 4])))
        teams = ['TOR', 'MTL', 'BOS', 'WPG', 'UTA'] + (['SEA'] if d >= 60 else [])
        order = rng.permutation(teams)
        for i in range(0, len(order) - 1, 2):
            home, away = str(order[i]), str(order[i + 1])
            hg, ag = int(rng.poisson(3.2)), int(rng.poisson(2.9))
            hg += hg == ag
            hsa, asa = int(rng.integers(22, 38)), int(rng.integers(22, 38))
            gid += 1
            rows.append({'game_id': str(2021000000 + gid), 'season': 2021, 'game_type': 'regular',
                         'game_date': day.strftime('%Y-%m-%d'), 'home': home, 'away': away,
                         'home_score': hg, 'away_score': ag, 'last_period': 'REG', 'home_sog': hsa, 'away_sog': asa,
                         'home_goalie_id': np.nan if gid % 17 == 0 else float(100 + 2 * (gid % 3) + i),
                         'home_goalie_sa': asa, 'home_goalie_ga': ag,
                         'away_goalie_id': float(200 + (gid % 4)), 'away_goalie_sa': hsa, 'away_goalie_ga': hg})
    return nhl.prepare(pd.DataFrame(rows))


def nhl_reference(games: pd.DataFrame, h: float, ks: list[float], train: pd.DataFrame | None = None,
                  first_day: str | None = None) -> pd.DataFrame:
    """`features` as it was: `day_ratings` refitted from scratch for every day."""
    rows = games if train is None else train
    out = []
    for day in sorted(games['day'].unique()):
        day = pd.Timestamp(day)
        if first_day is not None and day < pd.Timestamp(first_day):
            continue
        before = rows[rows['day'] < day]
        if len(before) < 100:
            continue
        rated = nhl.day_ratings(before, day, h)
        for g in games[games['day'] == day].itertuples():
            out.append({'game_id': g.game_id,
                        **rated.matchup(g.home, g.away, g.home_goalie_id, g.away_goalie_id, ks)})
    return pd.DataFrame(out)


def same(carried: pd.DataFrame, reference: pd.DataFrame, columns: list[str]) -> None:
    assert list(carried['game_id']) == list(reference['game_id']), 'the rows differ, or come in another order'
    for c in columns:
        gap = float(np.max(np.abs(carried[c].to_numpy(float) - reference[c].to_numpy(float))))
        assert gap < TOL, f'{c}: the carried ratings are {gap:.3g} from the refitted ones'


NHL_COLUMNS = ['goal_matchup', 'shot_matchup', 'goalie_matchup_500', 'goalie_matchup_4000']


def test_the_nhl_features_carried_day_to_day_are_the_ones_refitted_each_day() -> None:
    g = nhl_history()
    same(nhl.features(g, 45, [500, 4000]), nhl_reference(g, 45, [500, 4000]), NHL_COLUMNS)


def test_the_nhl_features_from_a_first_day_are_the_ones_refitted_each_day() -> None:
    g = nhl_history()
    first = str(g['day'].iloc[len(g) // 2].date())
    carried = nhl.features(g, 45, [500, 4000], first_day=first)
    assert carried['day'].min() >= pd.Timestamp(first)
    same(carried, nhl_reference(g, 45, [500, 4000], first_day=first), NHL_COLUMNS)


def test_v2s_features_with_boxes_left_out_are_the_ones_refitted_each_day() -> None:
    g = nhl_history()
    unusable = set(g['game_id'].iloc[::9])
    carried = v2.features(g, 45, [500, 4000], unusable)
    same(carried, nhl_reference(g, 45, [500, 4000], train=g[~g['game_id'].isin(unusable)]), NHL_COLUMNS)
    assert unusable & set(carried['game_id']), 'a game left out of the training rows is still forecast'


def test_the_carried_goalie_terms_are_the_ones_summed_from_scratch() -> None:
    g = nhl_history()
    day = pd.Timestamp(g['day'].iloc[-1])
    goalies = nhl.RollingGoalies(45)
    for _ in day_ratings.carried(g, [g['day'].iloc[0], day], [goalies]):
        pass
    got = goalies.terms().sort_index()
    want = nhl.goalie_terms(g[g['day'] < day], nhl.weights(g[g['day'] < day]['day'], day, 45)).sort_index()
    assert list(got.index) == list(want.index), 'a start with no goalie id became a goalie, or a goalie is missing'
    assert np.allclose(got.to_numpy(), want.to_numpy(), rtol=0, atol=TOL)


def nba_history(days: int = 150, seed: int = 5) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows, gid, day = [], 0, pd.Timestamp('2020-10-20')
    for d in range(days):
        day += pd.Timedelta(days=int(rng.choice([1, 1, 1, 3])))
        teams = [f'T{i:02d}' for i in range(8)] + (['NEW', 'ADD'] if d >= 70 else [])
        order = rng.permutation(teams)
        for i in range(0, len(order), 2):
            gid += 1
            margin = float(rng.normal(2, 11))
            hs, aws = 110 + round(margin / 2), 110 - round(margin / 2)
            hs += hs == aws
            rows.append({'game_id': str(gid), 'slate': str(day.date()), 'season': 2020, 'game_type': 'regular',
                         'home': str(order[i]), 'away': str(order[i + 1]), 'home_score': hs, 'away_score': aws,
                         'possessions': 98.0 + float(rng.normal(0, 3))})
    return nba.prepare(pd.DataFrame(rows))


def test_the_nba_features_carried_day_to_day_are_the_ones_refitted_each_day() -> None:
    g = nba_history()
    avail = pd.Series(0.0, index=g['game_id'])
    carried = nba.features(g, pd.DataFrame(), 40.0, 3.0, avail=avail)
    out = []
    for day in sorted(g['day'].unique()):
        day = pd.Timestamp(day)
        before = g[g['day'] < day]
        if len(before) < nba.MIN_TRAIN:
            continue
        rated = nba.day_ratings(before, day, 40.0, 3.0)
        out += [{'game_id': x.game_id, **rated.matchup(x.home, x.away)} for x in g[g['day'] == day].itertuples()]
    same(carried, pd.DataFrame(out), ['point_matchup', 'efficiency_matchup'])


@pytest.mark.parametrize('alpha', [0.5, 25.0])
def test_a_carried_fit_is_the_ridge_fit_with_the_same_teams_and_home_edge(alpha: float) -> None:
    g = nba_history(days=100)
    # the day NEW plays its first game: it is in the history but not yet in the fit
    day = pd.Timestamp(g.loc[(g['home'] == 'NEW') | (g['away'] == 'NEW'), 'day'].min())
    fit = day_ratings.RollingFit(['point_margin'], 40.0)
    for _ in day_ratings.carried(g, [d for d in sorted(g['day'].unique()) if d <= day], [fit]):
        pass
    before = g[g['day'] < day]
    edge, want = day_ratings.ridge_ratings(before, 'point_margin', day_ratings.weights(before['day'], day, 40.0), alpha)
    got_edge, got = fit.ratings('point_margin', alpha)
    assert set(got) == set(want), 'a team with no game yet is rated, or a team that played is not'
    assert got_edge == pytest.approx(edge, abs=TOL)
    assert all(got[t] == pytest.approx(want[t], abs=TOL) for t in want)


def test_the_carried_penalty_falls_on_the_teams_only() -> None:
    g = nba_history(days=40)
    fit = day_ratings.RollingFit(['point_margin'], 1e9)
    for _ in day_ratings.carried(g, [g['day'].max() + pd.Timedelta(days=1)], [fit]):
        pass
    edge, teams = fit.ratings('point_margin', 1e9)
    assert max(abs(v) for v in teams.values()) < 1e-3
    assert edge == pytest.approx(g['point_margin'].mean(), abs=1e-3), 'the home edge is penalised too'


def test_each_day_is_given_only_the_rows_before_it() -> None:
    g = nba_history(days=20)
    days = sorted(g['day'].unique())
    counts = [n for _, n in day_ratings.carried(g, days, [])]
    assert counts == [int((g['day'] < d).sum()) for d in days]
