"""Each model version's record on its own live picks (Stage 119 item 65).

src/sports/nfl/version_record.py groups the graded weeks by the model_version
each pick was saved under; generate_dashboard hands each Changelog entry its
record; src/dashboard/app_pages.js versionRecordText says it in a sentence.

Run with: pytest tests/test_version_record.py -v
"""
from __future__ import annotations

import json
import math
import re
import subprocess
from pathlib import Path

import pytest

from src.sports.nfl import version_record
from src.sports.nfl.config import VERSION_HISTORY
from tests.optional import require_tool

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'src' / 'dashboard' / 'app_pages.js').read_text(encoding='utf-8').replace('\r\n', '\n')


def g(version, won, a, b=None, market=None):
    return {'model_version': version, 'actual_home_win': won, 'model_a_home_win_prob': a,
            'model_b_home_win_prob': b, 'market_prob_home': market}


GRADED = {(2026, 1): [g('2.4', 1, 0.6, 0.7, 0.65), g('2.4', 0, 0.6, None, None), g('2.4', None, 0.5, 0.5, 0.5)],
          (2026, 2): [g('2.4', 0, 0.3, 0.2, 0.4)],
          (2026, 6): [g('2.6', 1, 0.4, 0.45, 0.5)]}


def test_each_version_counts_its_own_graded_games_and_leaves_a_tie_out():
    rec = version_record.by_version(GRADED)
    assert set(rec) == {'2.4', '2.6'}
    assert (rec['2.4']['games'], rec['2.6']['games']) == (3, 1)
    assert (rec['2.4']['first_week'], rec['2.4']['last_week']) == ('2026 week 1', '2026 week 2')


def test_the_lead_model_is_model_b_where_it_has_a_number_else_model_a():
    rec = version_record.by_version(GRADED)['2.4']
    # 0.7 home won: right; 0.6 (Model A, no B) home lost: wrong; 0.2 home lost: right.
    assert rec['right'] == 2
    want = (-math.log(0.7) - math.log(0.4) - math.log(0.8)) / 3
    assert rec['log_loss'] == round(want, 4)


def test_the_market_is_compared_only_on_the_games_it_priced():
    rec = version_record.by_version(GRADED)['2.4']
    assert rec['priced_games'] == 2
    assert rec['market_log_loss'] == round((-math.log(0.65) - math.log(0.6)) / 2, 4)
    assert rec['log_loss_priced'] == round((-math.log(0.7) - math.log(0.8)) / 2, 4)


def test_a_version_with_no_market_price_has_no_market_figure():
    rec = version_record.by_version({(2026, 1): [g('2.0', 1, 0.6)]})['2.0']
    assert rec['priced_games'] == 0 and rec['market_log_loss'] is None and rec['log_loss_priced'] is None


def test_every_entry_keeps_its_words_and_gains_its_record():
    rec = version_record.by_version(GRADED)
    out = version_record.with_records(VERSION_HISTORY, rec)
    assert [{k: v for k, v in e.items() if k != 'measured'} for e in out] == VERSION_HISTORY
    by = {e['version']: e['measured'] for e in out}
    assert by['2.6'] == rec['2.6'] and by['2.5'] is None


def test_the_page_gets_the_entries_with_their_records():
    src = (ROOT / 'src' / 'sports' / 'nfl' / 'generate_dashboard.py').read_text(encoding='utf-8')
    assert 'version_record.with_records(VERSION_HISTORY, version_record.by_version(all_graded))' in src


def text(m):
    fn = re.search(r'^function versionRecordText\(m\)\{.*?\n\}\n', APP, re.S | re.M)
    assert fn, 'versionRecordText is not findable -- re-anchor this guard'
    r = subprocess.run([require_tool('node'), '-e', fn.group(0) + f'console.log(versionRecordText({json.dumps(m)}));'],
                       capture_output=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def test_the_sentence_gives_the_games_the_span_the_wins_and_both_log_losses():
    m = version_record.by_version(GRADED)['2.4']
    assert text(m) == ("Its live record: 3 graded games (2026 week 1 to 2026 week 2); the board's pick won 2 (67%). "
                       f"Log loss {m['log_loss_priced']:.3f} against the market's {m['market_log_loss']:.3f} on the 2 "
                       "games it priced (lower is better).")


def test_one_week_is_named_once_and_a_version_without_prices_skips_the_market():
    m = version_record.by_version({(2026, 1): [g('2.0', 1, 0.6)]})['2.0']
    assert text(m) == "Its live record: 1 graded game (2026 week 1); the board's pick won 1 (100%)."


@pytest.mark.parametrize('m', [None, {'games': 0}])
def test_a_version_with_no_graded_pick_says_so(m):
    assert text(m) == 'No graded pick was saved under this version.'


def test_the_changelog_draws_the_record_under_each_entry_and_says_what_it_is_not():
    assert '${escapeHtml(versionRecordText(v.measured))}' in APP
    assert 'it does not rank one version against another' in APP
