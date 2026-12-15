"""Property tests for the day sports (Stage 117 item 31), as tests/test_properties.py is for the NFL's small
functions: what must hold for every input in a range, with hypothesis searching for a counterexample.

- The carried ratings (src/core/day_ratings.py `RollingFit`, Stage 117 item 32) are the ridge fit refitted from
  scratch, on any history: any number of teams joining at any time, any gaps between days, any half-life and lambda.
- A price's implied probability is a probability, and a shorter price never implies less (NHL and NBA `implied`).
- The margin-free home probability is a probability, is a coin flip when the two prices match, and mirrors when the
  sides swap (NHL `no_vig_home`).
- NBA availability is a share: between 0 and 1, and 1 when everyone expected plays.

Deterministic as tests/test_properties.py is: the same examples every run, nothing written.

Run with: pytest tests/test_properties_day.py -v
"""
import numpy as np
import pandas as pd
import pytest

from tests.optional import require

require('hypothesis')
from hypothesis import given, settings
from hypothesis import strategies as st

from src.core import day_ratings
from src.sports.nba import market as nba_market
from src.sports.nba import ratings as nba_ratings
from src.sports.nhl import market as nhl_market

PROPS = settings(derandomize=True, database=None, deadline=None, max_examples=150)
TEAMS = [f'T{i}' for i in range(6)]


@st.composite
def histories(draw):
    """A few dozen games among up to six teams, each team playing from a day of its own on, over days with gaps."""
    n_days = draw(st.integers(3, 12))
    gaps = draw(st.lists(st.integers(1, 9), min_size=n_days, max_size=n_days))
    start = {t: draw(st.integers(0, n_days - 1)) for t in TEAMS}
    rows, day = [], pd.Timestamp('2025-10-01')
    for d, gap in enumerate(gaps):
        day += pd.Timedelta(days=gap)
        playing = [t for t in TEAMS if start[t] <= d]
        for _ in range(draw(st.integers(0, 3))):
            if len(playing) < 2:
                break
            home, away = draw(st.lists(st.sampled_from(playing), min_size=2, max_size=2, unique=True))
            rows.append({'day': day, 'home': home, 'away': away,
                         'm': draw(st.floats(-20, 20, allow_nan=False, allow_infinity=False))})
    return pd.DataFrame(rows, columns=['day', 'home', 'away', 'm'])


@PROPS
@given(histories(), st.floats(5, 400), st.floats(0.01, 100))
def test_the_carried_fit_is_the_ridge_fit_on_any_history(games, half_life, alpha):
    if games.empty:
        return
    fit = day_ratings.RollingFit(['m'], half_life)
    days = sorted(games['day'].unique()) + [games['day'].max() + pd.Timedelta(days=1)]
    for day, played in day_ratings.carried(games, days, [fit]):
        before = games[games['day'] < day]
        assert played == len(before)
        if before.empty:
            continue
        edge, want = day_ratings.ridge_ratings(before, 'm', day_ratings.weights(before['day'], day, half_life), alpha)
        got_edge, got = fit.ratings('m', alpha)
        assert set(got) == set(want)
        assert got_edge == pytest.approx(edge, abs=1e-7)
        assert all(got[t] == pytest.approx(want[t], abs=1e-7) for t in want)


american = st.one_of(st.integers(-5000, -100), st.integers(100, 5000)).map(float)


@PROPS
@given(american, american)
def test_a_price_implies_a_probability_and_a_shorter_price_never_less(a, b):
    for implied in (nhl_market.implied, nba_market.implied):
        pa, pb = implied(a), implied(b)
        assert 0 < pa < 1 and 0 < pb < 1
        # shorter: more negative, or a smaller plus price
        shorter = (a < 0 <= b) or (a < 0 and b < 0 and a < b) or (a > 0 and b > 0 and a < b)
        if shorter:
            assert pa >= pb


@PROPS
@given(american, american)
def test_the_margin_free_home_probability_is_a_probability_and_mirrors(home, away):
    p = nhl_market.no_vig_home(home, away)
    assert 0 < p < 1
    assert nhl_market.no_vig_home(away, home) == pytest.approx(1 - p, abs=1e-12)
    assert nhl_market.no_vig_home(home, home) == pytest.approx(0.5, abs=1e-12)


minutes = st.dictionaries(st.sampled_from([f'p{i}' for i in range(10)]), st.floats(0, 48, allow_nan=False),
                          max_size=10)


@PROPS
@given(minutes, st.sets(st.sampled_from([f'p{i}' for i in range(12)])))
def test_availability_is_a_share_and_whole_when_everyone_plays(expected, playing):
    share = nba_ratings.availability(expected, playing)
    assert np.isfinite(share) and 0 <= share <= 1 + 1e-12
    assert nba_ratings.availability(expected, set(expected)) == pytest.approx(1.0)
