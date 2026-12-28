"""If you had followed the picks (Stage 120 item 59): src/core/accuracy.js flatStake / flatStakeHtml.

One unit on each graded pick with a price, at the price saved with the pick; education only, and the page says so.

Run with: pytest tests/test_flat_stake.py -v
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from tests.optional import require_tool

ROOT = Path(__file__).resolve().parents[1]
ACC = (ROOT / 'src' / 'core' / 'accuracy.js').read_text(encoding='utf-8').replace('\r\n', '\n')


def run(js):
    fns = ''.join(re.search(rf'^function {n}\(.*?\n\}}\n', ACC, re.S | re.M).group(0) for n in ('flatStake', 'flatStakeHtml'))
    r = subprocess.run([require_tool('node'), '-e', fns + f'console.log(JSON.stringify({js}));'],
                       capture_output=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def row(pick, result, hp, ap, home='BOS', away='TOR'):
    return {'g': {'home': home, 'away': away}, 'p': {'pick': pick, 'result': result, 'market': {'hp': hp, 'ap': ap}}}


GRADED = [row('BOS', 'correct', -150, 130),   # home favourite won: +100/150
          row('TOR', 'correct', -150, 130),   # away underdog won: +1.30
          row('BOS', 'wrong', 120, -140),     # lost: -1
          row('BOS', 'pending', -110, -110),  # not graded: skipped
          {'g': {'home': 'BOS', 'away': 'TOR'}, 'p': {'pick': 'BOS', 'result': 'correct'}}]  # no price: skipped


def test_each_priced_graded_pick_stakes_one_unit_at_its_own_price():
    got = run(f'flatStake({json.dumps(GRADED)})')
    assert (got['n'], got['won']) == (3, 2)
    assert abs(got['net'] - (100 / 150 + 1.30 - 1)) < 1e-12


def test_a_price_that_is_not_american_odds_is_skipped():
    assert run(f'flatStake({json.dumps([row("BOS", "correct", 50, -60)])})')['n'] == 0


def test_the_section_says_the_net_and_that_it_is_for_education_only():
    html = run(f'flatStakeHtml({json.dumps(GRADED)}, "nhl")')
    assert '<b>3</b> graded picks that had a price' in html and '<b>2</b> won' in html
    assert '<b>+0.97 units</b>' in html and '(+32.2% of the 3 staked)' in html
    assert 'For education only' in html and 'nothing on this page is advice to bet' in html
    assert "bookmaker's margin" in html


def test_a_loss_reads_as_a_minus():
    html = run(f'flatStakeHtml({json.dumps([row("BOS", "wrong", -110, -110)])}, "nba")')
    assert '<b>&minus;1.00 units</b>' in html and '(&minus;100.0% of the 1 staked)' in html


@pytest.mark.parametrize('graded', [[], None, [row('BOS', 'pending', -110, -110)]])
def test_nothing_shows_until_a_priced_pick_is_graded(graded):
    assert run(f'flatStakeHtml({json.dumps(graded)}, "nhl")') == ''


def test_both_day_sports_draw_it_after_the_closing_line_section():
    for sport, src in (('nhl', 'DATA.clv'), ('nba', 'BD.clv')):
        js = (ROOT / 'src' / 'sports' / sport / 'pages' / f'{sport}.js').read_text(encoding='utf-8').replace('\r\n', '\n')
        assert f"    ${{clvHtml({src}, '{sport}')}}\n    ${{flatStakeHtml(graded, '{sport}')}}\n" in js
