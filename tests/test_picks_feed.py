"""The public picks feed (Stage 124 item 97): src/site/feed.py and its place in the site build.

Run with: pytest tests/test_picks_feed.py -v
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

from src.site import feed

ROOT = Path(__file__).resolve().parents[1]
A = '{http://www.w3.org/2005/Atom}'
NOW = datetime(2026, 12, 14, 20, 0, tzinfo=UTC)
ROWS = [
    {'s': 'nhl', 't': '2026-12-15T00:00:00Z', 'a': 'BOS', 'h': 'TOR', 'g': '2025020500', 'k': 'pick', 'p': 'TOR', 'c': 58, 'e': False},
    {'s': 'nfl', 't': '2026-12-14T23:15:00Z', 'a': 'DEN', 'h': 'KC', 'g': '2026_week15-DEN-KC', 'k': 'pick', 'p': 'KC', 'c': 51, 'e': True},
    {'s': 'nba', 't': '2026-12-15T01:00:00Z', 'a': 'LAL', 'h': 'BOS', 'g': '0022600400', 'k': 'wait', 'l': None},
    {'s': 'nfl', 't': '2026-12-21T18:00:00Z', 'a': 'NE', 'h': 'BUF', 'g': '2026_week16-NE-BUF', 'k': 'lean', 'p': 'BUF', 'c': 70, 'e': False},
]


def parsed(rows=ROWS):
    return ET.fromstring(feed.atom(rows, NOW))


def test_only_saved_picks_go_out_in_start_order():
    es = parsed().findall(f'{A}entry')
    assert [e.find(f'{A}title').text for e in es] == ['NFL: DEN at KC, KC 51%', 'NHL: BOS at TOR, TOR 58%']


def test_an_entry_is_the_game_so_a_reader_shows_each_pick_once():
    e = parsed().findall(f'{A}entry')[0]
    assert e.find(f'{A}id').text == 'tag:lifeisgreat07.github.io,2026:pick/nfl/2026_week15-DEN-KC'
    assert e.find(f'{A}link').get('href') == 'https://lifeisgreat07.github.io/NFL-Model-2/nfl/#game/2026_week15-DEN-KC'
    assert parsed().findall(f'{A}entry')[1].find(f'{A}link').get('href').endswith('/NFL-Model-2/nhl/')


def test_the_summary_says_it_is_a_forecast_and_flags_a_near_coin_flip():
    es = parsed().findall(f'{A}entry')
    assert 'nearly a coin flip' in es[0].find(f'{A}summary').text
    assert 'coin flip' not in es[1].find(f'{A}summary').text
    assert all('not betting advice' in e.find(f'{A}summary').text for e in es)


def test_the_feed_is_valid_atom_with_its_own_address_and_time():
    root = parsed([])
    assert root.tag == f'{A}feed' and root.find(f'{A}updated').text == '2026-12-14T20:00:00Z'
    assert root.find(f"{A}link[@rel='self']").get('href').endswith('/picks.xml')
    assert root.findall(f'{A}entry') == []


def test_team_names_are_escaped():
    row = dict(ROWS[0], a='A&B', h='<C>', p='<C>')
    assert 'A&amp;B at &lt;C&gt;' in feed.atom([row], NOW)
    ET.fromstring(feed.atom([row], NOW))


def test_the_build_writes_it_for_published_sports_only(tmp_path):
    path = feed.add_feed(tmp_path, {'nhl'}, slate=lambda: ROWS)
    assert path == tmp_path / 'picks.xml'
    titles = [e.find(f'{A}title').text for e in ET.parse(path).getroot().findall(f'{A}entry')]
    assert titles == ['NHL: BOS at TOR, TOR 58%']


def test_a_failing_slate_leaves_the_site_as_built(tmp_path):
    def boom():
        raise RuntimeError('no schedule')
    assert feed.add_feed(tmp_path, {'nhl'}, slate=boom) is None and not (tmp_path / 'picks.xml').exists()


def test_build_site_adds_the_feed():
    src = (ROOT / 'src' / 'site' / 'build.py').read_text(encoding='utf-8')
    assert 'feed.add_feed(out, {r.sport for r in results if r.published and r.sport in SPORTS})' in src
