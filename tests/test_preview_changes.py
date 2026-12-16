"""What changed between a week's last preview and its lock (Stage 119 item 66).

The lock keeps the comparison before it deletes the preview
(src/sports/nfl/weekly_update.save_week, src/sports/nfl/preview_changes.py),
generate_dashboard sends it with the locked week, and the board says it in
one line (src/dashboard/app_ratings.js sincePreviewText).

Run with: pytest tests/test_preview_changes.py -v
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from src.sports.nfl import generate_dashboard, preview_changes
from src.sports.nfl import weekly_update as wu
from tests.optional import require_tool

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'src' / 'dashboard' / 'app_ratings.js').read_text(encoding='utf-8').replace('\r\n', '\n')
BODY = (ROOT / 'src' / 'dashboard' / 'body.html').read_text(encoding='utf-8').replace('\r\n', '\n')


def game(away, home, a, b=None, day='2026-12-13', home_qb='H QB', away_qb='A QB', **kw):
    return {'away': away, 'home': home, 'gameday': day, 'gametime_et': '13:00', 'model_a_home_win_prob': a,
            'model_b_home_win_prob': b, 'home_qb': home_qb, 'away_qb': away_qb, 'context_notes': [], **kw}


PREVIEW = [game('KC', 'DEN', 0.48, 0.47, previewed_utc='2026-12-08T11:05:00+00:00'),
           game('MIN', 'NE', 0.46, 0.41), game('BUF', 'MIA', 0.40, None)]
LOCK = [game('KC', 'DEN', 0.52, 0.53), game('MIN', 'NE', 0.46, 0.37, home_qb='Other QB'),
        game('BUF', 'MIA', 0.41, None), game('LV', 'LAC', 0.6, 0.6)]


# --- the comparison -------------------------------------------------------------

def test_a_pick_that_changed_side_is_named_and_the_others_are_not():
    rows = {(r['away'], r['home']): r for r in preview_changes.compare(PREVIEW, LOCK)['games']}
    assert rows[('KC', 'DEN')]['changed_side'] is True
    assert (rows[('KC', 'DEN')]['preview']['pick'], rows[('KC', 'DEN')]['lock']['pick']) == ('KC', 'DEN')
    assert rows[('MIN', 'NE')]['changed_side'] is False and rows[('BUF', 'MIA')]['changed_side'] is False


def test_the_lead_chance_is_model_b_where_it_has_one_else_model_a():
    rows = {(r['away'], r['home']): r for r in preview_changes.compare(PREVIEW, LOCK)['games']}
    assert rows[('MIN', 'NE')]['lock'] == {'model': 'model_b', 'home_prob': 0.37, 'pick': 'MIN'}
    assert rows[('BUF', 'MIA')]['preview'] == {'model': 'model_a', 'home_prob': 0.4, 'pick': 'BUF'}


def test_a_changed_starting_quarterback_is_kept_and_an_unchanged_one_is_not():
    rows = {(r['away'], r['home']): r for r in preview_changes.compare(PREVIEW, LOCK)['games']}
    assert rows[('MIN', 'NE')]['qb'] == {'home': ['H QB', 'Other QB']}
    assert 'qb' not in rows[('KC', 'DEN')]


def test_a_game_in_only_one_of_the_two_is_listed_apart():
    out = preview_changes.compare(PREVIEW, LOCK)
    assert out['only_in_lock'] == ['LV at LAC'] and out['only_in_preview'] == []
    assert len(out['games']) == 3


def test_a_week_is_recorded_once_and_never_rewritten(tmp_path):
    assert preview_changes.record(2026, 14, PREVIEW, LOCK, '2026-12-10T11:01:00+00:00', tmp_path)
    first = (tmp_path / 'preview_changes_2026.json').read_text(encoding='utf-8')
    assert not preview_changes.record(2026, 14, PREVIEW, LOCK[:1], '2026-12-11T00:00:00+00:00', tmp_path)
    assert (tmp_path / 'preview_changes_2026.json').read_text(encoding='utf-8') == first
    entry = json.loads(first)['2026_week14']
    assert entry['previewed_utc'] == '2026-12-08T11:05:00+00:00' and entry['locked_utc'].startswith('2026-12-10')


def test_a_week_with_no_preview_has_no_entry(tmp_path):
    assert not preview_changes.record(2026, 14, [], LOCK, 'now', tmp_path)
    assert not (tmp_path / 'preview_changes_2026.json').exists()


# --- the lock keeps it, and a failure never stops the lock -----------------------

@pytest.fixture
def folders(tmp_path, monkeypatch):
    pred = tmp_path / 'predictions'
    (pred / 'preview').mkdir(parents=True)
    monkeypatch.setattr(wu, 'PRED_DIR', pred)
    monkeypatch.setattr(wu, 'PREVIEW_DIR', pred / 'preview')
    monkeypatch.setattr(wu, 'RESULTS_DIR', tmp_path / 'results')
    # preview_changes' own default is somewhere else again, so a lock that stops passing its
    # results folder writes where these tests do not look (and never into the repository).
    monkeypatch.setattr(preview_changes, 'RESULTS_DIR', tmp_path / 'default-results')
    return pred, tmp_path / 'results'


def test_the_lock_keeps_what_changed_before_it_deletes_the_preview(folders):
    pred, results = folders
    (pred / 'preview' / '2026_week14.json').write_text(json.dumps(PREVIEW), encoding='utf-8')
    wu.save_week(LOCK, 2026, 14, preview=False)
    assert (pred / '2026_week14.json').exists() and not (pred / 'preview' / '2026_week14.json').exists()
    kept = json.loads((results / 'preview_changes_2026.json').read_text(encoding='utf-8'))
    assert [g['changed_side'] for g in kept['2026_week14']['games']] == [False, True, False]


def test_an_unreadable_preview_still_locks_the_week(folders):
    pred, results = folders
    (pred / 'preview' / '2026_week14.json').write_text('{not json', encoding='utf-8')
    wu.save_week(LOCK, 2026, 14, preview=False)
    assert (pred / '2026_week14.json').exists() and not (pred / 'preview' / '2026_week14.json').exists()
    assert not (results / 'preview_changes_2026.json').exists()


def test_every_sandboxed_lock_redirects_the_results_folder():
    """A test that runs weekly_update in a temporary folder redirects PREVIEW_DIR; the lock
    then also writes results/nfl/preview_changes_<season>.json, so that test must redirect
    RESULTS_DIR as well, or every run of it writes made-up weeks into the real file (it did:
    three of the four mutation shards for this branch left the file changed)."""
    missing = []
    for path in sorted((ROOT / 'tests').rglob('test_*.py')):
        text = path.read_text(encoding='utf-8')
        if path.name == 'test_paths.py' or "'PREVIEW_DIR'" not in text:
            continue
        if "'RESULTS_DIR'" not in text:
            missing.append(path.name)
    assert not missing, f'these sandboxes redirect PREVIEW_DIR but not RESULTS_DIR: {missing}'


def test_a_holding_run_records_nothing(folders):
    pred, results = folders
    wu.save_week(PREVIEW, 2026, 14, preview=True)
    assert not results.exists()


# --- the page ---------------------------------------------------------------------

def test_the_dashboard_sends_each_weeks_comparison(tmp_path):
    preview_changes.record(2026, 14, PREVIEW, LOCK, '2026-12-10T11:01:00+00:00', tmp_path)
    got = generate_dashboard.load_preview_changes(tmp_path)
    assert list(got) == [(2026, 14)] and len(got[(2026, 14)]['games']) == 3
    src = (ROOT / 'src' / 'sports' / 'nfl' / 'generate_dashboard.py').read_text(encoding='utf-8')
    assert "['since_preview'] = since" in src


def fn(name):
    m = re.search(rf'^function {name}\(.*?\n\}}\n', APP, re.S | re.M)
    assert m, f'{name} is not findable -- re-anchor this guard'
    return m.group(0)


def since_text(week):
    code = (fn('sincePreviewText') + fn('renderSincePreview')
            + "const el = {hidden: true, textContent: ''}; global.document = {getElementById: () => el};\n"
            + f'renderSincePreview({json.dumps(week)});\n'
            + 'console.log(JSON.stringify({hidden: el.hidden, text: el.textContent}));')
    r = subprocess.run([require_tool('node'), '-e', code], capture_output=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def entry(lock=LOCK, **extra):
    return {**preview_changes.compare(PREVIEW, lock), 'previewed_utc': '2026-12-08T11:05:00+00:00', **extra}


def test_the_line_names_each_pick_that_changed_side_and_when_the_preview_was():
    got = since_text({'games': [], 'since_preview': entry()})
    assert not got['hidden']
    assert got['text'].startswith('Since the preview of Dec 8: 1 of 3 picks changed side (KC at DEN, now DEN).')


def test_the_line_gives_the_biggest_move_for_the_picked_team():
    text = since_text({'games': [], 'since_preview': entry()})['text']
    assert 'The biggest move: DEN 47% in the preview, 53% at the lock (KC at DEN).' in text


def test_the_line_counts_the_games_with_a_different_quarterback():
    assert '1 game had a different starting quarterback by the lock.' in since_text(
        {'games': [], 'since_preview': entry()})['text']


def test_no_change_of_side_is_said_as_such():
    same = [game('KC', 'DEN', 0.48, 0.47), game('MIN', 'NE', 0.46, 0.41), game('BUF', 'MIA', 0.40, None)]
    text = since_text({'games': [], 'since_preview': entry(same)})['text']
    assert 'no pick of the 3 changed side.' in text and 'biggest move' not in text


def test_a_week_rebuilt_afterwards_says_so():
    assert "repository's history" in since_text({'games': [], 'since_preview': entry(rebuilt_from='git')})['text']


@pytest.mark.parametrize('week', [{'games': []}, {'games': [], 'preview': True, 'since_preview': {'games': [1]}}, None])
def test_nothing_shows_without_a_comparison_or_on_a_preview_week(week):
    assert since_text(week) == {'hidden': True, 'text': ''}


def test_the_board_has_the_line_hidden_until_it_is_filled():
    assert '<p class="board-note board-since-preview" id="board-since-preview" hidden></p>' in BODY
    board = (ROOT / 'src' / 'dashboard' / 'app_board.js').read_text(encoding='utf-8')
    assert 'renderSincePreview(weekData);' in board
