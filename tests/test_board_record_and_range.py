"""The day boards' season record (Stage 119 item 63, option A) and "how picks like this did" on each
picked card (item 67, option B): src/core/day_board.js and their places in nhl.js, nba.js and body.html.

Run with: pytest tests/test_board_record_and_range.py -v
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from tests.optional import require_tool

ROOT = Path(__file__).resolve().parents[1]
BOARD = (ROOT / 'src' / 'core' / 'day_board.js').read_text(encoding='utf-8').replace('\r\n', '\n')
NAMES = ('gradedPool', 'seasonRecordHtml', 'wilson', 'likeBin', 'likeThisHtml')


def run(expr):
    consts = re.search(r'^const LIKE_STEP = .*$', BOARD, re.M).group(0) + '\n'
    fns = ''.join(re.search(rf'^function {n}\(.*?\n\}}\n', BOARD, re.S | re.M).group(0) for n in NAMES)
    r = subprocess.run([require_tool('node'), '-e', consts + fns + f'console.log(JSON.stringify({expr}));'],
                       capture_output=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def pool(n_right, n_wrong, c, start=0):
    return [{'id': f'g{start + i}', 'c': c, 'right': i < n_right} for i in range(n_right + n_wrong)]


def test_the_pool_is_graded_picks_only_with_each_picks_own_chance():
    picks = {'a': {'result': 'correct', 'x': 0.6}, 'b': {'result': 'wrong', 'x': 0.7},
             'c': {'result': 'cancelled', 'x': 0.5}, 'd': {'result': None, 'x': 0.5}, 'e': {'result': 'correct', 'x': 0.5}}
    games = [{'id': k} for k in 'abcd']
    got = run(f'gradedPool({json.dumps(picks)}, {json.dumps(games)}, p => p.x)')
    assert got == [{'id': 'a', 'c': 0.6, 'right': True}, {'id': 'b', 'c': 0.7, 'right': False}]


def test_the_record_line_counts_and_links_to_every_pick():
    out = run(f'seasonRecordHtml({json.dumps(pool(3, 1, 0.6))})')
    assert '<b>3&ndash;1</b> on graded picks (75%)' in out and 'href="#accuracy"' in out
    assert run('seasonRecordHtml([])') == ''


def test_the_wilson_interval():
    lo, hi = run('wilson(41, 71)')
    assert round(lo, 3) == 0.462 and round(hi, 3) == 0.685
    assert run('wilson(0, 10)')[0] == 0 and run('wilson(10, 10)')[1] == 1


@pytest.mark.parametrize('c, want', [(0.5, [0.5, 0.55]), (0.6, [0.6, 0.65]), (0.649, [0.6, 0.65]),
                                     (0.7, [0.7, 1.01]), (0.93, [0.7, 1.01])], ids=str)
def test_each_chance_falls_in_its_five_point_band(c, want):
    assert [round(x, 4) for x in run(f'likeBin({c})')] == want


def test_like_this_reads_the_other_picks_in_the_same_band():
    p = pool(8, 4, 0.62) + pool(5, 0, 0.71, start=100) + [{'id': 'me', 'c': 0.61, 'right': False}]
    out = run(f'likeThisHtml(0.61, {json.dumps(p)}, "me")')
    assert 'Picks the model gave 60&ndash;65% this season won <b>67%</b> of the time (8 of 12)' in out
    lo, hi = run('wilson(8, 12)')
    assert f'<b>{round(lo * 100)}&ndash;{round(hi * 100)}%</b>' in out
    assert 'class="like-mark" style="left:61%"' in out


def test_too_few_says_so():
    out = run(f'likeThisHtml(0.61, {json.dumps(pool(5, 4, 0.62))}, "x")')
    assert '9 other graded picks at 60&ndash;65% this season: too few yet' in out


@pytest.mark.parametrize('sport', ['nhl', 'nba'])
def test_each_board_draws_both(sport):
    js = (ROOT / 'src' / 'sports' / sport / 'pages' / f'{sport}.js').read_text(encoding='utf-8').replace('\r\n', '\n')
    body = (ROOT / 'src' / 'sports' / sport / 'pages' / 'body.html').read_text(encoding='utf-8').replace('\r\n', '\n')
    assert "    ${likeThisHtml(pickChance(p, g), gradedPoolNow(), g.id)}\n" in js
    assert "  document.getElementById('board-record').innerHTML = seasonRecordHtml(gradedPoolNow());\n" in js
    assert '      </div>\n    </div>\n    <div id="board-record"></div>\n' in body
