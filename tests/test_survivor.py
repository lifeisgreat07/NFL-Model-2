"""The survivor pool helper on My Picks (Stage 124 item 99): survivorOptions and survivorHtml in
src/dashboard/app_board.js, its buttons in app_controls.js and its place in body.html.

Run with: pytest tests/test_survivor.py -v
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from tests.optional import require_tool

ROOT = Path(__file__).resolve().parents[1]
DASH = ROOT / 'src' / 'dashboard'
BOARD = (DASH / 'app_board.js').read_text(encoding='utf-8').replace('\r\n', '\n')


def fn(name):
    return re.search(rf'^function {name}\(.*?\n\}}\n', BOARD, re.S | re.M).group(0)


def run(expr):
    src = ('const SURVIVOR_SHOWN = 5;\n' + ''.join(fn(n) for n in ('escapeHtml', 'survivorOptions', 'survivorHtml'))
           + f'console.log(JSON.stringify({expr}));')
    r = subprocess.run([require_tool('node'), '-e', src], capture_output=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


GAMES = [{'home': 'KC', 'away': 'DEN', 'mktB_home': 80},
         {'home': 'NE', 'away': 'BUF', 'mktB_home': 30},
         {'home': 'LV', 'away': 'LAC', 'mktB_home': None}]


def test_each_unused_side_most_likely_first():
    got = run(f'survivorOptions({json.dumps(GAMES)}, ["KC"])')
    assert [(o['team'], o['chance'], o['home']) for o in got] == [('BUF', 70, False), ('NE', 30, True), ('DEN', 20, False)]


def test_a_game_without_model_bs_number_is_left_out():
    assert {o['team'] for o in run(f'survivorOptions({json.dumps(GAMES)}, [])')} == {'KC', 'DEN', 'NE', 'BUF'}


def test_ties_are_in_team_order_so_the_list_does_not_jump():
    got = run('survivorOptions([{home:"NYJ", away:"ATL", mktB_home:50}], [])')
    assert [o['team'] for o in got] == ['ATL', 'NYJ']


def test_the_block_shows_the_top_few_and_the_used_teams():
    many = [{'home': f'H{i}', 'away': f'A{i}', 'mktB_home': 50 + i} for i in range(8)]
    out = run(f'survivorHtml({json.dumps(many)}, ["H7", "A&B"])')
    assert out.count('class="survivor-row"') == 5 and 'H7</span>' not in out
    assert '<span class="survivor-team">H6</span>' in out and '56%' in out
    assert 'data-act="survivor-unuse" data-team="A&amp;B"' in out and 'in this browser only' in out


def test_nothing_left_says_so():
    assert 'No unused team has a game still to start' in run('survivorHtml([{home:"KC", away:"DEN", mktB_home:60}], ["KC", "DEN"])')


def test_the_buttons_and_the_place_on_the_page_are_wired():
    controls = (DASH / 'app_controls.js').read_text(encoding='utf-8')
    assert "'survivor-use': b => survivorToggle(b.dataset.team, true)," in controls
    assert "'survivor-unuse': b => survivorToggle(b.dataset.team, false)," in controls
    body = (DASH / 'body.html').read_text(encoding='utf-8').replace('\r\n', '\n')
    assert '<div class="game-grid" id="picks-grid"></div>\n    <div id="survivor-helper"></div>' in body
    assert '  renderPicksStreak(myPicks, times);\n  renderSurvivor();\n' in BOARD


def test_a_shared_week_never_shows_this_browsers_survivor_teams():
    assert "el.innerHTML = sharedPicksView || !weekData ? '' : survivorHtml(weekData.games, loadSurvivorUsed(), g => isPickLocked(g, Date.now()));" in fn('renderSurvivor')


def test_a_game_already_started_is_not_offered():
    got = run(f'survivorOptions({json.dumps(GAMES)}, [], g => g.home === "NE")')
    assert [o['team'] for o in got] == ['KC', 'DEN']
