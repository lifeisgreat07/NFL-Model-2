"""The several-book consensus spread (Stage 114 items 12 and 19): src/sports/nfl/consensus.py, its weekly
step, and the check it gives Season Accuracy through src/sports/nfl/closing_line.py.

Run with: pytest tests/test_nfl_consensus.py -v
"""
from __future__ import annotations

import json
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from src.sports.nfl import closing_line as cl
from src.sports.nfl import consensus as cs
from tests.optional import require_tool

ROOT = Path(__file__).resolve().parents[1]


def book(home, away, home_point):
    return {'key': 'b', 'markets': [{'key': 'spreads', 'outcomes': [
        {'name': home, 'price': -110, 'point': home_point}, {'name': away, 'price': -110, 'point': -home_point}]}]}


EVENTS = [
    {'home_team': 'Kansas City Chiefs', 'away_team': 'Denver Broncos', 'commence_time': '2026-12-20T18:00:00Z',
     'bookmakers': [book('Kansas City Chiefs', 'Denver Broncos', p) for p in (-3.0, -3.0, -6.0)]},
    {'home_team': 'Los Angeles Rams', 'away_team': 'New York Jets', 'commence_time': '2026-12-20T21:05:00Z',
     'bookmakers': [book('Los Angeles Rams', 'New York Jets', 2.5), {'key': 'x', 'markets': [{'key': 'h2h', 'outcomes': []}]}]},
    {'home_team': 'Nowhere FC', 'away_team': 'Denver Broncos', 'bookmakers': [book('Nowhere FC', 'Denver Broncos', 1.0)]},
]


def test_the_median_of_the_books_in_nflverses_sign():
    got = cs.consensus(EVENTS)
    assert got[('KC', 'DEN')] == {'spread': 3.0, 'books': 3, 'kickoff': '2026-12-20T18:00:00Z'}
    assert got[('LA', 'NYJ')]['spread'] == -2.5 and got[('LA', 'NYJ')]['books'] == 1
    assert len(got) == 2


def test_every_team_name_the_service_uses_is_known():
    assert len(cs.ABBR) == 32 and cs.ABBR['Los Angeles Chargers'] == 'LAC' and cs.ABBR['Washington Commanders'] == 'WAS'


def test_the_first_is_kept_the_last_replaced_and_started_games_left():
    ids = {('KC', 'DEN'): '2026_16_DEN_KC', ('LA', 'NYJ'): '2026_16_NYJ_LA'}
    saved = cs.record({}, cs.consensus(EVENTS), ids, datetime(2026, 12, 17, 11, tzinfo=UTC))
    later = dict(EVENTS[0], bookmakers=[book('Kansas City Chiefs', 'Denver Broncos', -6.0)])
    saved = cs.record(saved, cs.consensus([later, EVENTS[1]]), ids, datetime(2026, 12, 20, 17, tzinfo=UTC))
    assert saved['2026_16_DEN_KC']['first']['spread'] == 3.0 and saved['2026_16_DEN_KC']['last']['spread'] == 6.0
    assert saved['2026_16_NYJ_LA']['last']['at'] == '2026-12-20T17:00:00Z'
    late = cs.record({}, cs.consensus(EVENTS), ids, datetime(2026, 12, 20, 19, tzinfo=UTC))
    assert list(late) == ['2026_16_NYJ_LA']


def test_only_unplayed_games_get_an_id():
    sched = pd.DataFrame([{'game_id': '2026_15_DEN_KC', 'home_team': 'KC', 'away_team': 'DEN', 'home_score': 20.0},
                          {'game_id': '2026_16_DEN_KC', 'home_team': 'KC', 'away_team': 'DEN', 'home_score': float('nan')}])
    assert cs.game_ids(sched) == {('KC', 'DEN'): '2026_16_DEN_KC'}


def test_the_request_asks_for_spreads_only_so_it_costs_one_credit():
    seen = []
    assert cs.fetch('k', opener=lambda u: seen.append(u) or b'[]') == []
    assert 'markets=spreads' in seen[0] and 'regions=us' in seen[0] and seen[0].startswith(cs.URL)


def test_no_key_does_nothing(monkeypatch, capsys):
    monkeypatch.delenv('ODDS_API_KEY', raising=False)
    assert cs.main(['--season', '2026']) == 0 and 'No ODDS_API_KEY' in capsys.readouterr().out


def test_written_and_read_back(tmp_path):
    cs.write(2026, {'b': {'first': {}}, 'a': {'first': {}}}, tmp_path)
    assert list(cs.read(2026, tmp_path)) == ['a', 'b'] and cs.read(2025, tmp_path) == {}


def g(home, away, spread, b, won, week=13):
    return {'season': 2026, 'week': week, 'home': home, 'away': away, 'spread_line': spread,
            'model_a_home_win_prob': b, 'model_b_home_win_prob': b, 'actual_home_win': won}


GRADED = [g('KC', 'DEN', 3.0, 0.4, 0),   # picks DEN, consensus KC by 3.5: against, won
          g('NE', 'MIN', -2.0, 0.6, 0),  # picks NE, consensus MIN by 1: against, lost
          g('LV', 'LAC', 1.0, 0.55, 1)]  # picks LV, consensus LV: with
CLOSES = {(2026, 13, 'KC', 'DEN'): 3.0, (2026, 13, 'NE', 'MIN'): -2.0, (2026, 13, 'LV', 'LAC'): 1.0}
MARGINS = {(2026, 13, 'KC', 'DEN'): -3.0, (2026, 13, 'NE', 'MIN'): -7.0, (2026, 13, 'LV', 'LAC'): 3.0}
SEEN = {'2026_13_DEN_KC': {'first': {'spread': 3.5, 'books': 6}}, '2026_13_MIN_NE': {'first': {'spread': -1.0, 'books': 6}},
        '2026_13_LAC_LV': {'first': {'spread': 2.0, 'books': 5}}}


def test_the_check_counts_picks_with_and_against_the_consensus():
    k = cl.consensus_check(cl.rows(GRADED, CLOSES, MARGINS, SEEN))
    assert (k['n'], k['with_consensus'], k['against_consensus'], k['against_won'], k['against_lost']) == (3, 1, 2, 1, 1)
    # consensus misses: |3.5 - -3| = 6.5, |-1 - -7| = 6, |2 - 3| = 1 -> 4.5
    assert k['miss']['n'] == 3 and k['miss']['consensus'] == 4.5 and k['miss']['lock'] == round((6 + 5 + 2) / 3, 2)
    assert cl.consensus_check(cl.rows(GRADED, CLOSES, MARGINS)) is None


def test_the_id_is_nflverses():
    assert cl.nflverse_id(2026, 3, 'KC', 'DEN') == '2026_03_DEN_KC'


def html(k):
    app = (ROOT / 'src' / 'dashboard' / 'app_accuracy.js').read_text(encoding='utf-8').replace('\r\n', '\n')
    fn = re.search(r'^function consensusHtml\(k\)\{.*?\n\}\n', app, re.S | re.M).group(0)
    r = subprocess.run([require_tool('node'), '-e', fn + f'console.log(JSON.stringify(consensusHtml({json.dumps(k)})));'],
                       capture_output=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_the_page_says_the_check():
    out = html(cl.consensus_check(cl.rows(GRADED, CLOSES, MARGINS, SEEN)))
    assert 'consensus favourite <b>1</b> of 3 times and went against it <b>2</b>, winning <b>1</b> of the 2' in out
    assert 'the consensus by <b>4.5</b>' in out
    assert html(None) == ''
    app = (ROOT / 'src' / 'dashboard' / 'app_accuracy.js').read_text(encoding='utf-8')
    assert '${spreadErrorHtml(c.spread_error)}${consensusHtml(c.consensus)}</div>' in app


def test_the_weekly_run_reads_it_right_after_the_lock_and_never_risks_a_pick():
    wf = (ROOT / '.github' / 'workflows' / 'nfl-weekly-update.yml').read_text(encoding='utf-8')
    step = wf[wf.index('- name: Read the consensus line'):].split('\n      - name:', 1)[0]  # this step only
    assert 'continue-on-error: true' in step and 'ODDS_API_KEY: ${{ secrets.ODDS_API_KEY }}' in step
    assert wf.index('- name: Generate/lock in this week') < wf.index('- name: Read the consensus line')
