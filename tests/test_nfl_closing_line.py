"""The NFL's closing line value (Stage 114, second part): src/sports/nfl/closing_line.py, its weekly step and
the Season Accuracy section (src/dashboard/app_accuracy.js nflClvHtml).

Run with: pytest tests/test_nfl_closing_line.py -v
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pandas as pd
import pytest

from src.sports.nfl import closing_line as cl
from src.sports.nfl import generate_dashboard as gd
from tests.optional import require_tool

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'src' / 'dashboard' / 'app_accuracy.js').read_text(encoding='utf-8').replace('\r\n', '\n')


def g(home, away, spread, a, b=None, won=1, week=13):
    return {'season': 2026, 'week': week, 'home': home, 'away': away, 'spread_line': spread,
            'model_a_home_win_prob': a, 'model_b_home_win_prob': b, 'actual_home_win': won}


GRADED = [g('KC', 'DEN', -3.0, 0.6, 0.45, won=0),   # Model B (the lead) picks DEN; -3 -> -4.5: 1.5 points toward DEN
          g('NE', 'MIN', 2.0, 0.6, None, won=1),     # picks NE (Model A); 2 -> 1: 1 point against NE
          g('LV', 'LAC', None, 0.5, 0.5),            # no lock spread: left out
          g('BUF', 'MIA', 1.0, 0.55, 0.55)]          # no close: left out
CLOSES = {(2026, 13, 'KC', 'DEN'): -4.5, (2026, 13, 'NE', 'MIN'): 1.0}


def test_each_pick_is_measured_toward_its_own_side_in_points_and_in_chance():
    rs = {r['home']: r for r in cl.rows(GRADED, CLOSES)}
    assert set(rs) == {'KC', 'NE'}
    assert rs['KC']['pick'] == 'DEN' and rs['KC']['pick_model'] == 'model_b' and rs['KC']['points_moved'] == 1.5
    assert rs['NE']['pick'] == 'NE' and rs['NE']['pick_model'] == 'model_a' and rs['NE']['points_moved'] == -1.0
    assert rs['KC']['market']['home_prob'] == round(cl.spread_prob(-3.0), 4)
    assert rs['KC']['close_prob'] == round(cl.spread_prob(-4.5), 4)


def test_the_spread_reads_as_the_weekly_runs_market_chance():
    from src.sports.nfl import weekly_update
    for s in (-7.0, -1.5, 0.0, 3.0):
        assert abs(cl.spread_prob(s) - float(weekly_update.market_prob(s))) < 1e-12


def test_the_summary_counts_both_moves_and_the_mean_in_points():
    s = cl.summary(cl.rows(GRADED, CLOSES))
    assert (s['picks_with_close'], s['toward_model'], s['against_model']) == (2, 1, 1)
    assert s['mean_points_moved'] == 0.25 and s['graded_with_close'] == 2


def test_only_played_games_give_a_close():
    sched = pd.DataFrame([{'season': 2026, 'week': 13, 'home_team': 'KC', 'away_team': 'DEN', 'home_score': 20.0,
                           'spread_line': -4.5},
                          {'season': 2026, 'week': 15, 'home_team': 'KC', 'away_team': 'LV', 'home_score': float('nan'),
                           'spread_line': -9.0}])
    assert cl.closing_spreads(sched) == {(2026, 13, 'KC', 'DEN'): -4.5}


def test_the_file_is_written_and_the_dashboard_reads_the_latest(tmp_path):
    cl.write(2025, GRADED[:1], CLOSES, tmp_path)
    cl.write(2026, GRADED, CLOSES, tmp_path)
    got = gd.load_clv(tmp_path)
    assert got['season'] == 2026 and got['picks_with_close'] == 2 and 'not a bet' in got['note']
    assert gd.load_clv(tmp_path / 'none') is None
    src = (ROOT / 'src' / 'sports' / 'nfl' / 'generate_dashboard.py').read_text(encoding='utf-8')
    assert "accuracy_js['clv'] = load_clv()" in src


def html(c):
    fn = re.search(r'^function nflClvHtml\(c\)\{.*?\n\}\n', APP, re.S | re.M).group(0)
    r = subprocess.run([require_tool('node'), '-e', fn + f'console.log(JSON.stringify(nflClvHtml({json.dumps(c)})));'],
                       capture_output=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_the_section_says_the_moves_and_the_three_log_losses():
    c = cl.summary(cl.rows(GRADED, CLOSES))
    out = html(c)
    assert 'toward the picked side <b>1</b> times, away from it <b>1</b>' in out and '<b>+0.25</b> points' in out
    assert 'The market at kickoff' in out and 'never a bet' in out


@pytest.mark.parametrize('c', [None, {'picks_with_close': 0}])
def test_nothing_until_a_pick_has_a_close(c):
    assert html(c) == ''


def test_the_weekly_run_writes_it_after_grading_without_risking_the_run():
    wf = (ROOT / '.github' / 'workflows' / 'nfl-weekly-update.yml').read_text(encoding='utf-8')
    step = wf[wf.index('- name: Closing line value'):wf.index('- name: Check for model drift')]
    assert 'continue-on-error: true' in step and 'python -m src.sports.nfl.closing_line' in step
    assert wf.index('- name: Grade any completed weeks') < wf.index('- name: Closing line value')
    assert '+ againstMarketHtml(accuracy.against_market);\n  el.innerHTML += nflClvHtml(accuracy.clv);' in APP
