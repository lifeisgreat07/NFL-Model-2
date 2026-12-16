"""A pick split into a starting point and one term per feature (Stage 119 item 61)."""
from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest

from src.core import pick_parts
from src.core.day_backtest import estimator


def _fitted(columns: list[str], seed: int = 3) -> tuple[object, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    x = pd.DataFrame(rng.normal(size=(400, len(columns))) * [1.0, 3.0, 0.5][:len(columns)] + 2.0, columns=columns)
    logit = 0.3 + x.to_numpy() @ np.array([0.8, -0.2, 1.5][:len(columns)])
    y = (rng.random(400) < 1 / (1 + np.exp(-(logit - logit.mean())))).astype(int)
    return estimator().fit(x, y), x


def test_the_parts_add_up_to_the_models_probability() -> None:
    model, x = _fitted(['a', 'b', 'c'])
    for i in (0, 7, 99):
        row = x.iloc[[i]]
        got = pick_parts.parts(model, row)
        assert got is not None and set(got['terms']) == {'a', 'b', 'c'}
        assert pick_parts.total(got) == pytest.approx(model.predict_proba(row)[0, 1], abs=1e-3)
        pick_parts.check(got, float(model.predict_proba(row)[0, 1]))


def test_a_game_at_the_training_average_is_all_starting_point() -> None:
    model, x = _fitted(['a', 'b'])
    got = pick_parts.parts(model, x.mean().to_frame().T)
    assert got is not None and all(abs(t) < 1e-3 for t in got['terms'].values())


def test_a_term_points_the_way_its_feature_moved_the_pick() -> None:
    model, x = _fitted(['a', 'b'])
    high, low = x.mean().to_frame().T, x.mean().to_frame().T
    high['a'] += 2
    low['a'] -= 2
    assert pick_parts.parts(model, high)['terms']['a'] > 0 > pick_parts.parts(model, low)['terms']['a']


def test_columns_in_another_order_are_refused() -> None:
    model, x = _fitted(['a', 'b'])
    with pytest.raises(ValueError, match='not the ones'):
        pick_parts.parts(model, x.iloc[[0]][['b', 'a']])


def test_more_than_one_row_is_refused() -> None:
    model, x = _fitted(['a', 'b'])
    with pytest.raises(ValueError, match='one game'):
        pick_parts.parts(model, x.iloc[:2])


def test_a_model_that_is_not_the_registered_pipeline_gives_no_parts() -> None:
    class Fixed:
        def predict_proba(self, x: pd.DataFrame) -> np.ndarray:
            return np.array([[0.4, 0.6]])
    assert pick_parts.parts(Fixed(), pd.DataFrame([{'a': 1.0}])) is None


def test_parts_that_do_not_add_up_are_caught() -> None:
    with pytest.raises(ValueError, match='add up'):
        pick_parts.check({'base': 0.0, 'terms': {'a': 1.0}}, 0.5)


def test_alone_is_each_terms_chance_from_the_starting_point() -> None:
    got = pick_parts.alone({'base': np.log(3), 'terms': {'a': np.log(3), 'b': -np.log(3)}})
    assert got == {'base': 75.0, 'a': 90.0, 'b': 50.0}


def test_the_nhl_pick_carries_both_models_parts_and_they_add_up() -> None:
    from src.sports.nhl import backtest, daily
    k = 2000
    cols = ['goal_matchup', 'shot_matchup', backtest.goalie_column(k)]
    rng = np.random.default_rng(5)
    table = pd.DataFrame(rng.normal(size=(300, 3)), columns=cols)
    table['home_win'] = (rng.random(300) < 0.55).astype(int)
    table['home_prob'] = rng.uniform(0.3, 0.7, 300)
    model_a, model_b = daily.fit_models(table, k)
    game = pd.Series({'game_id': 1, 'season': 2026, 'slate': '2026-12-10', 'start_utc': '2026-12-11T00:00:00Z',
                      'home': 'MTL', 'away': 'ANA'})
    feats = dict(zip(cols, [0.3, -0.8, 0.01]))
    line = {'home_prob': 0.6}
    rec = daily.pick_record(game, feats, k, model_a, model_b, line, {}, datetime(2026, 12, 10, tzinfo=UTC))
    assert set(rec['parts']['model_b']['terms']) == set(cols) | {'market_logit'}
    pick_parts.check(rec['parts']['model_a'], rec['model_a'])
    pick_parts.check(rec['parts']['model_b'], rec['model_b'])
    no_price = daily.pick_record(game, feats, k, model_a, model_b, None, {}, datetime(2026, 12, 10, tzinfo=UTC))
    assert no_price['parts']['model_b'] is None and no_price['parts']['model_a'] is not None


def test_the_nba_pick_carries_both_models_parts_and_they_add_up() -> None:
    from src.sports.nba import daily
    cols = list(daily.A_COLUMNS)
    rng = np.random.default_rng(6)
    table = pd.DataFrame(rng.normal(size=(300, len(cols))), columns=cols)
    table['home_win'] = (rng.random(300) < 0.58).astype(int)
    table['home_prob'] = rng.uniform(0.2, 0.8, 300)
    models = daily.fit_models(table)
    game = pd.Series({'game_id': 2, 'season': 2026, 'slate': '2026-12-10', 'start_utc': '2026-12-11T00:30:00Z',
                      'home': 'BKN', 'away': 'NO'})
    feats = dict(zip(cols, rng.normal(size=len(cols))))
    price = {'source': 'espn', 'home_prob': 0.5}
    rec = daily.pick_record(game, feats, models, price, {'read': True, 'home': 1.0, 'away': 1.0}, None,
                            datetime(2026, 12, 10, tzinfo=UTC))
    pick_parts.check(rec['parts']['model_a'], rec['model_a'])
    pick_parts.check(rec['parts']['model_b'], rec['model_b'])
    assert set(rec['parts']['model_a']['terms']) == set(cols)
