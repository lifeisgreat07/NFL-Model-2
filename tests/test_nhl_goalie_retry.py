"""The NHL's goalie page is read again after a failed fetch; the Canada feed says when it priced nothing.

Stage 108 (Mark, 2026-11-29: "get everything done").

1. Daily Faceoff's starting-goalie page answered GitHub's runners with a 403
   on 3 of 116 NHL daily runs from 2026-11-01 to 11-29 (each an evening
   run), and those runs saved their picks on each club's last starter
   (#671's comments on 11-28 and 11-29). Mark's PC read the page at once.
   `read_goalie_page` reads it again after 60 and 60 seconds, for a day
   with games locking only.
2. On 2026-11-29 at 14:01 UTC the US price feed was read three times and
   the Canada feed was tried and priced nothing, but the log said only the
   US feed's two "read again" lines and DEGRADED. The run now says the
   Canada feed was tried.

Run with: pytest tests/test_nhl_goalie_retry.py -v
"""
from __future__ import annotations

import json
import urllib.error
from datetime import UTC, datetime
from pathlib import Path

NOW = datetime(2026, 11, 29, 14, 1, tzinfo=UTC)
SRC = (Path(__file__).resolve().parents[1] / 'src' / 'sports' / 'nhl' / 'daily.py').read_text(encoding='utf-8')


def forbidden():
    return urllib.error.HTTPError('https://www.dailyfaceoff.com/starting-goalies/2026-11-29', 403,
                                  'Forbidden', None, None)


def pages(*answers):
    """A get() answering the goalie page from `answers` in turn (an Exception raises)."""
    answers, calls = list(answers), []

    def get(url):
        calls.append(url)
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a
    return get, calls


# --- 1. the goalie page --------------------------------------------------------

def test_a_403_is_read_again_and_the_later_page_used(capsys):
    from src.sports.nhl import daily, goalies
    get, calls = pages(forbidden(), b'<page>')
    slept = []
    assert daily.read_goalie_page(get, '2026-11-29', sleep=slept.append) == b'<page>'
    assert calls == [f'{goalies.SOURCE}/2026-11-29'] * 2 and slept == [60]
    out = capsys.readouterr().out
    assert 'goalies for 2026-11-29: HTTP Error 403: Forbidden; read again in 60 s' in out
    assert 'DEGRADED' not in out, 'a retry line must not raise the alert; only the run\'s own line does'


def test_three_failed_fetches_raise_the_last_as_before():
    from src.sports.nhl import daily
    get, calls = pages(forbidden(), forbidden(), TimeoutError('timed out'))
    slept = []
    try:
        daily.read_goalie_page(get, '2026-11-29', sleep=slept.append)
    except OSError as exc:
        assert 'timed out' in str(exc)
    else:
        raise AssertionError('three failed fetches returned a page')
    assert len(calls) == 3 and slept == [60, 60]


def test_a_page_read_the_first_time_waits_for_nothing():
    from src.sports.nhl import daily
    get, calls = pages(b'<page>')
    slept = []
    assert daily.read_goalie_page(get, '2026-11-29', sleep=slept.append) == b'<page>'
    assert len(calls) == 1 and slept == []


def test_with_no_waits_the_page_is_read_once():
    from src.sports.nhl import daily
    get, calls = pages(forbidden())
    try:
        daily.read_goalie_page(get, '2026-11-30', sleep=lambda s: None, waits=())
    except OSError:
        pass
    assert len(calls) == 1


def test_the_run_retries_only_a_day_with_games_locking():
    assert ("page = read_goalie_page(get, day, waits=GOALIE_RETRY_WAITS if day in locking_days else ())"
            in SRC)
    assert 'GOALIE_RETRY_WAITS = (60, 60)' in SRC
    # The run's own DEGRADED line after the last failure is unchanged (tests/test_priced.py reads it).
    assert "print(f\"{'DEGRADED: ' if day in locking_days else ''}goalies for {day}: {exc}\")" in SRC


# --- 2. the Canada feed's line ---------------------------------------------------

def feed(book, *game_ids):
    def side(price):
        return {'abbrev': 'X', 'odds': [{'description': 'MONEY_LINE_2_WAY', 'value': price}]}
    return json.dumps({'bettingPartner': {'name': book},
                       'games': [{'gameId': g, 'startTimeUTC': '2026-11-29T17:00:00Z',
                                  'homeTeam': side(-150), 'awayTeam': side(130)} for g in game_ids]}).encode()


def market_get(us, ca):
    from src.sports.nhl import market
    us = list(us)

    def get(url):
        a = us.pop(0) if url == market.SOURCE else ca
        if isinstance(a, Exception):
            raise a
        return a
    return get


def test_a_canada_feed_pricing_nothing_says_it_was_tried(capsys):
    from src.sports.nhl import daily
    daily.read_locking_market(market_get([feed('DraftKings')] * 3, feed('FanDuel', 7)), NOW, ['1'],
                              sleep=lambda s: None)
    out = capsys.readouterr().out
    assert "market: the league's Canada feed priced none of the 1 games locking either" in out
    assert '(not read' not in out


def test_an_unreadable_canada_feed_says_why(capsys):
    from src.sports.nhl import daily
    daily.read_locking_market(market_get([feed('DraftKings')] * 3, TimeoutError('timed out')), NOW, ['1'],
                              sleep=lambda s: None)
    assert ("market: the league's Canada feed priced none of the 1 games locking either (not read: timed out)"
            in capsys.readouterr().out)


def test_a_canada_feed_that_is_used_or_not_needed_prints_no_either_line(capsys):
    from src.sports.nhl import daily
    daily.read_locking_market(market_get([feed('DraftKings')] * 3, feed('FanDuel', 1)), NOW, ['1'],
                              sleep=lambda s: None)
    daily.read_locking_market(market_get([feed('DraftKings', 1)], None), NOW, ['1'], sleep=lambda s: None)
    assert 'either' not in capsys.readouterr().out
