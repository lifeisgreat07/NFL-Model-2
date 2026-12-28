"""The Team Deep-Dive's percentile bars (Stage 120 item 53): percentileOf and percentileHtml in
src/dashboard/app_team.js.

Run with: pytest tests/test_percentile_bars.py -v
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from tests.optional import require_tool

ROOT = Path(__file__).resolve().parents[1]
TEAM = (ROOT / 'src' / 'dashboard' / 'app_team.js').read_text(encoding='utf-8').replace('\r\n', '\n')


def run(expr):
    src = (re.search(r'^const PCT_ROWS = \[.*?\n\];\n', TEAM, re.S | re.M).group(0)
           + ''.join(re.search(rf'^function {n}\(.*?\n\}}\n', TEAM, re.S | re.M).group(0) for n in ('percentileOf', 'percentileHtml'))
           + f'console.log(JSON.stringify({expr}));')
    r = subprocess.run([require_tool('node'), '-e', src], capture_output=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


LEAGUE = [{'team': 'AAA', 'off': 0.10, 'def': -0.05, 'net': 0.15, 'sos': 0.01},
          {'team': 'BBB', 'off': 0.05, 'def': 0.02, 'net': 0.03, 'sos': 0.02},
          {'team': 'CCC', 'off': -0.02, 'def': 0.04, 'net': -0.06, 'sos': -0.01},
          {'team': 'DDD', 'off': 0.00, 'def': 0.00, 'net': 0.00, 'sos': 0.00}]


def test_the_share_of_the_others_it_beats():
    assert run('percentileOf(5, [1, 2, 3, 9], 1)') == 0.75
    assert run('percentileOf(5, [1, 2, 3, 9], -1)') == 0.25
    assert run('percentileOf(5, [5, 5], 1)') == 0
    assert run('percentileOf(5, [], 1)') is None


def test_defense_runs_the_other_way_and_the_schedule_says_harder():
    out = run(f'percentileHtml("AAA", {json.dumps(LEAGUE)})')
    assert out.count('class="pct-row"') == 4
    assert '<span class="pct-label">Defense</span>' in out and out.count('Better than 3 of 3') == 3
    assert 'Harder than 2 of 3' in out and 'style="width:67%"' in out


def test_a_weak_team_reads_weak():
    out = run(f'percentileHtml("CCC", {json.dumps(LEAGUE)})')
    assert 'Better than 0 of 3' in out and 'style="width:0%"' in out


def test_nothing_for_a_team_without_ratings_and_missing_measures_left_out():
    assert run(f'percentileHtml("ZZZ", {json.dumps(LEAGUE)})') == ''
    thin = [dict(t, sos=None) for t in LEAGUE]
    assert run(f'percentileHtml("AAA", {json.dumps(thin)})').count('class="pct-row"') == 3


def test_the_team_page_draws_them_under_the_team_name():
    assert "+ renderTeamNews(team)\n    + percentileHtml(team, teams)\n" in TEAM
