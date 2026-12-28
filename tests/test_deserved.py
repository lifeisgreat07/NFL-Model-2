"""Who deserved to win (Stage 119 item 62).

src/sports/nfl/deserved.py sets each offence's expected points added per play
side by side for every finished game; generate_dashboard gives a graded card
its row; src/dashboard/app_board.js deservedLine says it beside the result.

Run with: pytest tests/test_deserved.py -v
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pandas as pd
import pytest

from src.sports.nfl import deserved, generate_dashboard
from tests.optional import require_tool

ROOT = Path(__file__).resolve().parents[1]
BOARD = (ROOT / 'src' / 'dashboard' / 'app_board.js').read_text(encoding='utf-8').replace('\r\n', '\n')


def plays(home_epas, away_epas, home_score=24, away_score=17, week=13, extra=()):
    rows = [{'season': 2026, 'week': week, 'home_team': 'KC', 'away_team': 'DEN', 'posteam': 'KC',
             'play_type': 'run', 'epa': e} for e in home_epas]
    rows += [{'season': 2026, 'week': week, 'home_team': 'KC', 'away_team': 'DEN', 'posteam': 'DEN',
              'play_type': 'pass', 'epa': e} for e in away_epas]
    rows += list(extra)
    df = pd.DataFrame(rows)
    df['total_home_score'], df['total_away_score'] = home_score, away_score
    return df


def test_each_offence_is_measured_per_play_and_the_better_one_deserved_it():
    (row,) = deserved.by_game(plays([0.3, 0.1], [-0.2, 0.0, 0.1]))
    assert (row['home_epa_play'], row['away_epa_play']) == (0.2, round(-0.1 / 3, 3))
    assert (row['home_plays'], row['away_plays']) == (2, 3)
    assert row['deserved'] == 'KC' and row['winner'] == 'KC'


def test_the_team_that_played_better_can_be_the_one_that_lost():
    (row,) = deserved.by_game(plays([-0.3, -0.1], [0.2, 0.2], home_score=21, away_score=20))
    assert row['deserved'] == 'DEN' and row['winner'] == 'KC'


def test_closer_than_the_margin_is_called_even():
    (row,) = deserved.by_game(plays([0.10], [0.06]))
    assert row['deserved'] is None


def test_only_runs_and_passes_with_an_epa_count():
    noise = [{'season': 2026, 'week': 13, 'home_team': 'KC', 'away_team': 'DEN', 'posteam': 'KC',
              'play_type': 'punt', 'epa': -5.0},
             {'season': 2026, 'week': 13, 'home_team': 'KC', 'away_team': 'DEN', 'posteam': 'KC',
              'play_type': 'run', 'epa': None}]
    (row,) = deserved.by_game(plays([0.2], [0.0], extra=noise))
    assert row['home_epa_play'] == 0.2 and row['home_plays'] == 1


def test_a_tie_has_no_winner():
    (row,) = deserved.by_game(plays([0.2], [0.0], home_score=20, away_score=20))
    assert row['winner'] is None


def test_the_file_holds_the_season_by_week_and_the_dashboard_reads_it(tmp_path):
    df = pd.concat([plays([0.2], [0.0], week=13), plays([0.0], [0.3], week=2)])
    path = deserved.write(2026, df, tmp_path)
    assert list(json.loads(path.read_text(encoding='utf-8'))) == ['2026_week2', '2026_week13']
    got = generate_dashboard.load_deserved(tmp_path)
    assert got[(2026, 13)][('KC', 'DEN')]['deserved'] == 'KC'


def test_only_a_graded_card_gets_it():
    rows = {('KC', 'DEN'): {'home_epa_play': 0.2, 'away_epa_play': 0.0, 'deserved': 'KC'}}
    games = [{'home': 'KC', 'away': 'DEN', 'graded': True}, {'home': 'KC', 'away': 'DEN', 'graded': False}]
    out = generate_dashboard.attach_deserved(games, rows)
    assert out[0]['deserved'] == rows[('KC', 'DEN')] and 'deserved' not in out[1]
    src = (ROOT / 'src' / 'sports' / 'nfl' / 'generate_dashboard.py').read_text(encoding='utf-8')
    assert 'attach_deserved(build_games_js(preds, graded_lookup,' in src


def line(g):
    esc = (ROOT / 'src' / 'core' / 'escape.js').read_text(encoding='utf-8')
    fn = re.search(r'^function deservedLine\(g\)\{.*?\n\}\n', BOARD, re.S | re.M)
    assert fn, 'deservedLine is not findable -- re-anchor this guard'
    r = subprocess.run([require_tool('node'), '-e', esc + fn.group(0) + f'console.log(deservedLine({json.dumps(g)}));'],
                       capture_output=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


G = {'home': 'KC', 'away': 'DEN', 'graded': True, 'actual_home_win': 1}


def test_the_line_names_who_played_better_and_whether_they_won():
    assert line({**G, 'deserved': {'home_epa_play': 0.21, 'away_epa_play': -0.04, 'deserved': 'KC'}}) == (
        'KC played better (DEN &minus;0.04, KC +0.21 expected points a play), and won.')
    assert line({**G, 'deserved': {'home_epa_play': -0.1, 'away_epa_play': 0.12, 'deserved': 'DEN'}}) == (
        'DEN played better (DEN +0.12, KC &minus;0.10 expected points a play), though KC won.')


def test_an_even_game_says_so():
    assert line({**G, 'deserved': {'home_epa_play': 0.1, 'away_epa_play': 0.08, 'deserved': None}}).startswith(
        'Played about even (')


@pytest.mark.parametrize('g', [{**G, 'graded': False, 'deserved': {'home_epa_play': 0.1, 'away_epa_play': 0, 'deserved': 'KC'}},
                               G])
def test_nothing_shows_before_grading_or_without_a_row(g):
    assert line(g) == ''


def test_the_card_draws_it_and_the_weekly_run_writes_it_without_risking_the_run():
    assert '${deservedLine(g) ? `<div class="card-news">${deservedLine(g)}</div>` : \'\'}' in BOARD
    wf = (ROOT / '.github' / 'workflows' / 'nfl-weekly-update.yml').read_text(encoding='utf-8')
    step = wf[wf.index('- name: Who deserved to win'):].split('\n      - name:', 1)[0]  # this step only
    assert 'continue-on-error: true' in step and 'python -m src.sports.nfl.deserved' in step
    assert wf.index('- name: Grade any completed weeks') < wf.index('- name: Who deserved to win')


# --- the NHL: shots on goal beside a graded result -----------------------------------

NHL = (ROOT / 'src' / 'sports' / 'nhl' / 'pages' / 'nhl.js').read_text(encoding='utf-8').replace('\r\n', '\n')


def test_the_nhl_site_reads_each_games_shots_from_the_box_scores(tmp_path, monkeypatch):
    from src.core.sport import SportPaths
    from src.sports.nhl import site
    hist = tmp_path / 'data' / 'nhl' / 'history'
    hist.mkdir(parents=True)
    (hist / 'boxscores_2026.csv').write_text(
        'game_id,home_sog,away_sog\n2026020001,35,22\n2026020002,,30\n', encoding='utf-8')
    monkeypatch.setattr(site, 'PATHS', SportPaths('nhl', root=tmp_path))
    assert site.shots(2026) == {'2026020001': [22, 35]}
    assert site.shots(2025) == {}
    src = (ROOT / 'src' / 'sports' / 'nhl' / 'site.py').read_text(encoding='utf-8')
    assert "'shots': {gid: v for gid, v in shots(season).items() if gid in picks}," in src


def shots_line(g, p, sog):
    esc = (ROOT / 'src' / 'core' / 'escape.js').read_text(encoding='utf-8')
    day = (ROOT / 'src' / 'core' / 'day_board.js').read_text(encoding='utf-8').replace('\r\n', '\n')
    fns = [re.search(rf'^function {n}\(.*?\n\}}\n', src, re.S | re.M) for n, src in (('shotsLine', NHL), ('winnerOf', day))]
    assert all(fns), 're-anchor this guard'
    code = esc + ''.join(f.group(0) for f in fns) + f'console.log(shotsLine({json.dumps(g)}, {json.dumps(p)}, {json.dumps(sog)}));'
    r = subprocess.run([require_tool('node'), '-e', code], capture_output=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


NG = {'home': 'BOS', 'away': 'TOR', 'status': 'final', 'hs': 3, 'as': 2}


def test_the_nhl_line_names_who_outshot_whom_and_whether_they_won():
    assert shots_line(NG, {'result': 'correct'}, [35, 22]) == (
        '<div class="nhl-shots">TOR outshot BOS by 13 (TOR 35, BOS 22), though BOS won.</div>')
    assert shots_line(NG, {'result': 'missed'}, [20, 31]).endswith('BOS outshot TOR by 11 (TOR 20, BOS 31), and won.</div>')
    assert 'Shots on goal even' in shots_line(NG, {'result': 'correct'}, [25, 25])


@pytest.mark.parametrize('p, sog', [({'result': 'pending'}, [30, 20]), ({'result': 'correct'}, None), (None, [30, 20])])
def test_the_nhl_line_waits_for_a_grade_and_the_shots(p, sog):
    assert shots_line(NG, p, sog) == ''


def test_the_nhl_card_draws_it():
    assert '${shotsLine(g, p, (DATA.shots || {})[g.id])}' in NHL
