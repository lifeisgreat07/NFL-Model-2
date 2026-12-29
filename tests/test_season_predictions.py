"""Pre-registered season predictions (Stage 124 item 69): src/sports/nfl/season_predictions.py, its weekly
step and the Season Accuracy section.

Run with: pytest tests/test_season_predictions.py -v
"""
from __future__ import annotations

import json
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from src.sports.nfl import generate_dashboard as gd
from src.sports.nfl import season_predictions as sp
from tests.optional import require_tool

ROOT = Path(__file__).resolve().parents[1]
T0 = datetime(2026, 12, 10, 11, 3, tzinfo=UTC)


def odds(played, remaining, teams, season=2026):
    return {'season': season, 'games_played': played, 'games_remaining': remaining, 'n_simulations': 10000,
            'teams': [{'team': t, 'division': 'X', 'playoff_pct': p, 'division_win_pct': d} for t, p, d in teams]}


MID = odds(193, 79, [('SF', 99.96, 99.4), ('NE', 40.0, 10.0)])
END = odds(272, 0, [('SF', 100.0, 100.0), ('NE', 0.0, 0.0)])


def test_each_week_is_registered_once_and_never_changed():
    saved: dict = {}
    assert sp.register(saved, MID, T0)
    assert saved['registrations']['193'] == {'registered_at': '2026-12-10T11:03:00Z', 'games_remaining': 79,
                                             'teams': {'SF': [100.0, 99.4], 'NE': [40.0, 10.0]}}
    again = odds(193, 79, [('SF', 50.0, 50.0), ('NE', 50.0, 50.0)])
    assert not sp.register(saved, again, T0) and saved['registrations']['193']['teams']['NE'] == [40.0, 10.0]


def test_nothing_is_registered_once_the_season_is_over():
    assert not sp.register({}, END, T0)


def test_the_outcome_waits_for_the_last_game():
    assert sp.outcome(MID) is None
    assert sp.outcome(END) == {'SF': [1, 1], 'NE': [0, 0]}


def test_the_brier_score_and_the_flat_forecaster():
    saved: dict = {}
    sp.register(saved, MID, T0)
    g = sp.grade(saved, sp.outcome(END))['graded']
    # SF: (1.0 - 1)^2 = 0, NE: 0.4^2 = 0.16 -> 0.08; divisions: (0.994 - 1)^2 = 0.000036, 0.1^2 = 0.01 -> 0.005018
    assert g['by_registration']['193'] == {'playoff': 0.08, 'division': 0.005}
    assert g['flat'] == {'playoff': round(((1 - 14 / 32) ** 2 + (14 / 32) ** 2) / 2, 4), 'division': round((0.75 ** 2 + 0.25 ** 2) / 2, 4)}


def test_the_run_registers_then_grades(tmp_path):
    (tmp_path / 'playoff_odds.json').write_text(json.dumps(MID), encoding='utf-8')
    assert 'registered' in sp.run(2026, T0, tmp_path)
    assert 'already registered' in sp.run(2026, T0, tmp_path)
    assert 'not 2027' in sp.run(2027, T0, tmp_path)
    (tmp_path / 'playoff_odds.json').write_text(json.dumps(END), encoding='utf-8')
    assert 'graded' in sp.run(2026, T0, tmp_path)
    saved = json.loads(sp.path_for(2026, tmp_path).read_text(encoding='utf-8'))
    assert list(saved['registrations']) == ['193'] and saved['graded']['by_registration']['193']['playoff'] == 0.08
    s = gd.season_predictions_summary(tmp_path)
    assert s['count'] == 1 and s['rows'][0] == {'games_played': 193, 'registered_at': '2026-12-10T11:03:00Z',
                                               'playoff': 0.08, 'division': 0.005}
    assert gd.season_predictions_summary(tmp_path / 'none') is None


def html(s):
    app = (ROOT / 'src' / 'dashboard' / 'app_accuracy.js').read_text(encoding='utf-8').replace('\r\n', '\n')
    fn = re.search(r'^function seasonPredictionsHtml\(s\)\{.*?\n\}\n', app, re.S | re.M).group(0)
    r = subprocess.run([require_tool('node'), '-e', fn + f'console.log(JSON.stringify(seasonPredictionsHtml({json.dumps(s)})));'],
                       capture_output=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_the_page_says_it_is_waiting_then_shows_the_grades():
    s = {'count': 11, 'first': '2026-10-09T02:10:25Z', 'last': '2026-12-10T11:03:34Z', 'graded': None, 'rows': []}
    out = html(s)
    assert '11 registrations so far, the latest on Dec 10' in out and 'since Oct 9' in out and '<table' not in out
    s.update(graded={'flat': {'playoff': 0.246, 'division': 0.1875}},
             rows=[{'games_played': 193, 'registered_at': '2026-12-10T11:03:34Z', 'playoff': 0.08, 'division': 0.005}])
    out = html(s)
    assert '<td class="num">0.080</td><td class="num">0.005</td>' in out and 'scores 0.246 for the playoffs' in out
    assert html(None) == ''


def test_the_weekly_run_registers_without_risking_a_pick_and_the_page_draws_it():
    wf = (ROOT / '.github' / 'workflows' / 'nfl-weekly-update.yml').read_text(encoding='utf-8')
    step = wf[wf.index('- name: Register the season predictions'):].split('\n      - name:', 1)[0]  # this step only
    assert 'continue-on-error: true' in step and 'python -m src.sports.nfl.season_predictions' in step
    app = (ROOT / 'src' / 'dashboard' / 'app_accuracy.js').read_text(encoding='utf-8')
    assert "el.insertAdjacentHTML('beforeend', seasonPredictionsHtml(accuracy.season_predictions));" in app
    src = (ROOT / 'src' / 'sports' / 'nfl' / 'generate_dashboard.py').read_text(encoding='utf-8')
    assert "accuracy_js['season_predictions'] = season_predictions_summary()" in src


def test_the_registrations_on_main_came_from_commits_before_the_season_ended():
    saved = json.loads(sp.path_for(2026).read_text(encoding='utf-8'))
    regs = saved['registrations']
    assert len(regs) >= 11 and all(r['games_remaining'] > 0 for r in regs.values())
