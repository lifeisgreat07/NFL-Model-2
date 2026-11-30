"""The week the NFL page opens on, and My Picks' week in the address.

Stage 107 (Mark, 2026-11-29: "it's opening next week before this week is
even done", on a phone and on the desktop).

1. Week 13 was held twice (the Thanksgiving pattern), so its preview was
   saved on Thursday 2026-11-26, and the board and My Picks opened on it
   while week 12's Sunday and Monday games were still to be played: the
   page opened on the newest week saved, a preview included. openingWeekKey
   (run here under node) keeps the locked week while it has a game not
   graded whose kickoff is less than four hours ago or still to come.
2. My Picks kept no week in the address, so a reload went back to the
   opening week while the browser restored the old scroll, mid-list in a
   different week's games. #picks/<week> is read and written as
   #board/<week> is.

Run with: pytest tests/test_opening_week.py -v
"""
import json
import re
import shutil
import subprocess

import pytest

from src.core.template_parts import JOINED_TEMPLATE
from tests.js_source import function_source
from tests.optional import require_tool

NODE = shutil.which('node')


def week(n, games, preview=False):
    w = {'season': 2026, 'week': n, 'games': games}
    if preview:
        w['preview'] = True
    return w


def game(day, time='13:00', graded=False):
    g = {'gameday': day, 'gametime_et': time}
    if graded:
        g['graded'] = True
    return g


# Week 12 as it stood on 2026-11-29: Sunday's games graded by evening, Sunday
# night (LV at CLE, 20:20 ET = 01:20 UTC Monday) and Monday night to come.
WEEK12 = week(12, [game('2026-11-26', '13:00', graded=True),
                   game('2026-11-29', '13:00', graded=True),
                   game('2026-11-29', '20:20'),
                   game('2026-11-30', '20:15')])
WEEK13 = week(13, [game('2026-12-03', '20:15'), game('2026-12-06')], preview=True)
CASES = {
    # name: (weeks, newest, now)
    'sunday_evening': ({'2026_week12': WEEK12, '2026_week13': WEEK13}, '2026_week13', '2026-11-30T00:40:00Z'),
    'monday_night_on': ({'2026_week12': WEEK12, '2026_week13': WEEK13}, '2026_week13', '2026-12-01T03:00:00Z'),
    # Monday 20:15 ET is 01:15 UTC Tuesday; four hours on is 05:15 UTC.
    'monday_night_over': ({'2026_week12': WEEK12, '2026_week13': WEEK13}, '2026_week13', '2026-12-01T05:16:00Z'),
    'just_before_over': ({'2026_week12': WEEK12, '2026_week13': WEEK13}, '2026_week13', '2026-12-01T05:14:00Z'),
    'all_graded': ({'2026_week12': week(12, [game('2026-11-30', '20:15', graded=True)]),
                    '2026_week13': WEEK13}, '2026_week13', '2026-11-30T12:00:00Z'),
    'newest_is_locked': ({'2026_week12': WEEK12, '2026_week13': week(13, WEEK13['games'])},
                         '2026_week13', '2026-11-30T00:40:00Z'),
    'no_known_kickoff': ({'2026_week12': week(12, [{}]), '2026_week13': WEEK13}, '2026_week13',
                         '2026-11-30T00:40:00Z'),
    'only_a_preview': ({'2026_week13': WEEK13}, '2026_week13', '2026-11-30T00:40:00Z'),
    'no_weeks': ({}, None, '2026-11-30T00:40:00Z'),
}


@pytest.fixture(scope='module')
def src():
    return JOINED_TEMPLATE.read_text(encoding='utf-8').replace('\r\n', '\n')


@pytest.fixture(scope='module')
def opened(src):
    require_tool('node')
    js = ''.join(function_source(src, f) for f in ('easternOffsetHours', 'kickoffInstant'))
    m = re.search(r'const WEEK_PLAYING_MS = .*?\n', src)
    assert m, 'WEEK_PLAYING_MS is not findable -- re-anchor this guard'
    js += m.group(0) + function_source(src, 'openingWeekKey')
    js += f'const C = {json.dumps(CASES)};\n'
    js += ('const out = {};\n'
           'for(const [k, [ws, newest, now]] of Object.entries(C)){\n'
           '  const keys = Object.keys(ws).sort((a, b) => ws[a].week - ws[b].week);\n'
           '  out[k] = openingWeekKey(keys, ws, newest, Date.parse(now));\n'
           '}\n'
           'process.stdout.write(JSON.stringify(out));')
    r = subprocess.run([NODE, '-e', js], capture_output=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_the_page_opens_on_the_week_being_played_not_the_next_weeks_preview(opened):
    assert opened['sunday_evening'] == '2026_week12', (
        "on Sunday evening of week 12 the page opened on week 13's preview")
    assert opened['monday_night_on'] == '2026_week12'
    assert opened['just_before_over'] == '2026_week12'


def test_the_preview_opens_once_the_last_game_is_four_hours_old(opened):
    assert opened['monday_night_over'] == '2026_week13'


def test_a_week_with_every_game_graded_opens_the_preview(opened):
    assert opened['all_graded'] == '2026_week13'


def test_a_locked_newest_week_and_the_edges_open_the_newest(opened):
    assert opened['newest_is_locked'] == '2026_week13'
    assert opened['no_known_kickoff'] == '2026_week13', 'a game with no known kickoff held the page back'
    assert opened['only_a_preview'] == '2026_week13'
    assert opened['no_weeks'] is None


def test_the_board_and_my_picks_open_on_the_opening_week(src):
    line = 'const openingWeek = openingWeekKey(weekKeysSorted, weeks, latestWeekKey, Date.now());\n'
    assert line in src
    assert 'let currentBoardWeek = openingWeek;' in src
    assert 'let currentPicksWeek = openingWeek;' in src
    assert src.count('}, openingWeek);') == 2, 'the board and My Picks selects must both start on openingWeek'
    assert 'latestWeekKey' not in src.split(line, 1)[1], (
        'something after openingWeek still opens on the newest week, previews included')


# --- 2. My Picks' week in the address -------------------------------------------

@pytest.fixture(scope='module')
def routes(src):
    require_tool('node')
    code = re.search(r'const ROUTE_PAGES = .*?\nfunction experimentSlug\(.*?\n\}\n', src, re.S)
    assert code, 'the route functions are not findable -- re-anchor this guard'
    known = {'weeks': ['2026_week12', '2026_week13'], 'teams': [], 'experiments': []}
    js = (code.group(0) + f'\nconst K={json.dumps(known)};'
          'process.stdout.write(JSON.stringify({'
          'week: parseRoute("#picks/2026_week12", K), bad: parseRoute("#picks/1999_week1", K),'
          'bare: parseRoute("#picks", K), share: parseRoute("#picks/2026_week12&picks=abc", K),'
          'hash: routeHash({page: "picks", week: "2026_week12"}), plain: routeHash({page: "picks"})}));')
    r = subprocess.run([NODE, '-e', js], capture_output=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_a_my_picks_week_is_read_from_the_address(routes):
    assert routes['week'] == {'page': 'picks', 'week': '2026_week12'}
    assert routes['bad'] == {'page': 'picks'}
    assert routes['bare'] == {'page': 'picks'}
    assert routes['share'] is None, 'a share link after a My Picks week must stay a share link'


def test_a_my_picks_week_is_written_to_the_address(routes):
    assert routes['hash'] == '#picks/2026_week12'
    assert routes['plain'] == '#picks'


def test_changing_my_picks_week_replaces_the_address_and_a_reload_reads_it(src):
    wire = re.search(r'\(function wireRoutes\(\)\{.*?\n\}\)\(\);', src, re.S).group(0)
    assert "picksWeek.addEventListener('change', ()=> replaceRoute('picks'))" in wire
    current = function_source(src, 'currentRoute')
    assert ("if(page === 'picks') return {page, week: currentPicksWeek !== openingWeek ? "
            "currentPicksWeek : undefined};") in current
    apply = function_source(src, 'applyRoute')
    assert "if(r.page === 'picks' && !inSharedView()){" in apply
    assert "document.getElementById('picks-week-select')" in apply
