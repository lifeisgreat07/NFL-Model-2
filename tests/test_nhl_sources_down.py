"""No optional source stops the NHL's picks being saved (2026-10-11).

On 2026-10-10 the 21:00 UTC daily run read the league's odds feed, the
read timed out three times, and the exception ended the run before it saved
anything. The next run came after puck drop, so nine games started with no
pick (issues #423 and #424), and a pick can never be made after its game
starts. The NBA's run already read its prices this way; the NHL's did not.

The run is driven whole, as `tests/test_daily_end_to_end.py` drives it, over
the committed history and schedule, with each outside source answered by a
stub. Here the odds feed times out, or every club's roster cannot be
read, and every locked game must still get its pick, saying why it has no
price or which goalie it fell back to. Each whole run takes about half a
minute, so the cases that need one are kept to three (a five-run version
pushed Booth's audit past its 20-minute limit twice, #427); the ways a
feed can fail are checked against `read_market` alone.

Run with: pytest tests/test_nhl_sources_down.py -v
"""
from __future__ import annotations

import json
from datetime import UTC, datetime

import pandas as pd
import pytest

from tests.shared_tables import share_nhl_features
from tests.test_daily_end_to_end import committed_schedule, temp_paths

SEASON = 2026
NOW = datetime(2026, 10, 10, 16, 30, tzinfo=UTC)


def drive(tmp_path, monkeypatch, capsys, market_answer=None, roster_down=False, projected=False):
    """Run the NHL's daily run once; return (stdout, saved picks)."""
    from src.sports.nhl import daily, goalies, history, injuries, market

    sched = committed_schedule('nhl', SEASON, NOW)
    share_nhl_features(monkeypatch)
    monkeypatch.setattr(daily, 'PATHS', temp_paths(tmp_path, 'nhl'))
    monkeypatch.setattr(daily.nhl_schedule, 'load_schedule', lambda s, *a, **k: sched.copy())
    have = history.HISTORY / f'boxscores_{SEASON}.csv'
    stored = pd.read_csv(have, dtype={'game_id': str}) if have.exists() else None
    monkeypatch.setattr(daily, 'refresh_season', lambda s, sc, *a, **k: stored.copy())
    if projected:
        monkeypatch.setattr(daily.goalies, 'parse_faceoff', lambda text, now: [])
        monkeypatch.setattr(daily.goalies, 'attach_games', lambda rows, games: [
            {'game_id': str(g['game_id']), 'home_goalie': 'Home Keeper', 'home_status': 'Confirmed',
             'away_goalie': 'Away Keeper', 'away_status': 'Likely'} for g in games])
        monkeypatch.setattr(daily.goalies, 'record', lambda rows, path: 0)

    monkeypatch.setattr(daily, '_sleep', lambda seconds: None)  # the US feed's re-reads wait for nothing here

    def get(url: str) -> bytes:
        if url in (market.SOURCE, market.FALLBACK):
            if isinstance(market_answer, Exception):
                raise market_answer
            return market_answer if market_answer is not None else b'{"games": []}'
        if url.startswith(goalies.SOURCE):
            return b'<html></html>'
        if 'roster' in url:
            if roster_down:
                raise TimeoutError('The read operation timed out')
            return b'{"goalies": []}'
        if url == injuries.source(SEASON):
            raise OSError('no injury report in this test')
        raise AssertionError(f'unexpected fetch: {url}')

    assert daily.main(now=NOW, get=get) == 0
    out = capsys.readouterr().out
    folder = tmp_path / 'predictions' / str(SEASON)
    picks = [json.loads(p.read_text(encoding='utf-8')) for p in sorted(folder.glob('*.json'))]
    locked = [ln for ln in out.splitlines() if ln.startswith('saved ')]
    assert picks and len(picks) == len(locked), 'every locked game gets its pick'
    return out, picks


@pytest.mark.slow
def test_an_odds_feed_that_times_out_still_saves_every_pick(tmp_path, monkeypatch, capsys):
    out, picks = drive(tmp_path, monkeypatch, capsys, market_answer=TimeoutError('The read operation timed out'))
    assert 'market: odds feed not read, every pick made without a price' in out
    for rec in picks:
        assert rec['market'] is None and rec['model_b'] is None and rec['pick_model'] == 'model_a'


@pytest.mark.parametrize('answer', [TimeoutError('timed out'), ConnectionResetError('reset'),
                                    b'<html>Bad gateway</html>'], ids=['timeout', 'reset', 'not-json'])
def test_read_market_answers_no_prices_for_a_feed_it_cannot_read(answer):
    from src.sports.nhl import daily

    def get(url):
        if isinstance(answer, Exception):
            raise answer
        return answer

    lines, missing = daily.read_market(get, NOW)
    assert lines == [] and len(missing) == 1 and missing[0].startswith('odds feed not read')


@pytest.mark.slow
def test_a_roster_that_cannot_be_read_still_saves_every_pick(tmp_path, monkeypatch, capsys):
    """Each club falls back to the rule's goalie (Stage 113), and the reason on the pick
    is the true one: not 'not a goalie on the current roster', which would
    accuse a goalie of not being on a roster nobody read."""
    out, picks = drive(tmp_path, monkeypatch, capsys, roster_down=True, projected=True)
    assert "not read, the rule's goalie is used" in out
    for rec in picks:
        for side, name in (('home', 'Home Keeper'), ('away', 'Away Keeper')):
            assert rec['goalies'][side]['basis'] == 'rule'
            assert rec['goalies'][side]['rule'] in ('usual', 'back_to_back')
            assert rec['goalies'][side]['note'] == f'{name} is projected, but the roster was not read'


@pytest.mark.slow
def test_a_projected_goalie_on_a_read_roster_keeps_the_roster_reason(tmp_path, monkeypatch, capsys):
    """With the rosters read (and empty), the old reason stands."""
    _, picks = drive(tmp_path, monkeypatch, capsys, projected=True)
    for rec in picks:
        assert rec['goalies']['home']['note'] == 'Home Keeper is not a goalie on the current roster'


# --- Mark, 2026-11-28: the US feed read again, then the Canada feed ----------------------------

def feed(book, *game_ids):
    """A partner-game payload pricing each game two ways."""
    def side(price):
        return {'abbrev': 'X', 'odds': [{'description': 'MONEY_LINE_2_WAY', 'value': price}]}
    return json.dumps({'bettingPartner': {'name': book},
                       'games': [{'gameId': g, 'startTimeUTC': '2026-11-27T17:00:00Z',
                                  'homeTeam': side(-150), 'awayTeam': side(130)} for g in game_ids]}).encode()


def answers(us, ca=None):
    """A get() that answers the US feed from `us` in turn (an Exception raises) and the Canada feed with `ca`."""
    from src.sports.nhl import market
    us = list(us)
    calls = []

    def get(url):
        calls.append(url)
        a = us.pop(0) if url == market.SOURCE else ca
        if isinstance(a, Exception):
            raise a
        return a
    return get, calls


def test_a_us_feed_pricing_a_locking_game_is_read_once():
    from src.sports.nhl import daily, market
    get, calls = answers([feed('DraftKings', 1)])
    slept = []
    rows, _ = daily.read_locking_market(get, NOW, ['1'], sleep=slept.append)
    assert calls == [market.SOURCE] and slept == [] and rows[0]['book'] == 'DraftKings'


def test_an_empty_us_feed_is_read_again_and_its_later_answer_used(capsys):
    from src.sports.nhl import daily, market
    get, calls = answers([feed('DraftKings'), feed('DraftKings'), feed('DraftKings', 1)])
    slept = []
    rows, _ = daily.read_locking_market(get, NOW, ['1'], sleep=slept.append)
    assert calls == [market.SOURCE] * 3 and slept == [60, 60]
    assert rows[0]['book'] == 'DraftKings' and rows[0]['read_utc'] == '2026-10-10T16:32:00Z'
    assert 'DEGRADED' not in capsys.readouterr().out


def test_a_us_feed_still_empty_hands_over_to_the_canada_feed_and_says_so(capsys):
    from src.sports.nhl import daily, market
    get, calls = answers([feed('DraftKings', 9)] * 3, feed('FanDuel', 1, 2))
    rows, _ = daily.read_locking_market(get, NOW, ['1', '2'], sleep=lambda s: None)
    assert calls == [market.SOURCE] * 3 + [market.FALLBACK]
    assert {r['book'] for r in rows} == {'FanDuel'} and {r['source'] for r in rows} == {market.FALLBACK}
    out = capsys.readouterr().out
    assert "the league's Canada feed (FanDuel) priced 2 and is used" in out and 'DEGRADED' not in out


def test_an_unreadable_us_feed_also_hands_over_without_a_false_degraded_line(capsys):
    from src.sports.nhl import daily
    get, _ = answers([TimeoutError('timed out')] * 3, feed('FanDuel', 1))
    rows, _ = daily.read_locking_market(get, NOW, ['1'], sleep=lambda s: None)
    assert rows[0]['book'] == 'FanDuel'
    assert 'DEGRADED' not in capsys.readouterr().out


def test_with_neither_feed_pricing_a_locking_game_the_us_answer_stands(capsys):
    from src.sports.nhl import daily
    get, _ = answers([TimeoutError('timed out')] * 3, feed('FanDuel', 7))
    rows, missing = daily.read_locking_market(get, NOW, ['1'], sleep=lambda s: None)
    assert rows == [] and missing[0].startswith('odds feed not read')
    assert 'DEGRADED: odds feed: not read' in capsys.readouterr().out


def test_a_run_locking_nothing_reads_the_us_feed_once():
    from src.sports.nhl import daily, market
    get, calls = answers([feed('DraftKings')])
    daily.read_locking_market(get, NOW, [], sleep=lambda s: None)
    assert calls == [market.SOURCE]


def test_the_daily_run_reads_its_locking_prices_this_way():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / 'src' / 'sports' / 'nhl' / 'daily.py').read_text(encoding='utf-8')
    assert 'lines, missing = read_locking_market(get, now, decision.lock)' in src
