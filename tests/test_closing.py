"""Closing prices and closing line value (Stage 114): src/core/closing.py and the day sports' daily runs.

Run with: pytest tests/test_closing.py -v
"""
import json
import math
from pathlib import Path

import pytest

from src.core import closing

ROOT = Path(__file__).resolve().parents[1]


def item(name, close=None, open_=None):
    """One ESPN odds item; open/close moneylines as ESPN writes them, objects with 'american'."""
    def side(ml_close, ml_open):
        out = {'moneyLine': 999}
        if ml_close is not None:
            out['close'] = {'moneyLine': {'american': ml_close, 'value': 1.0}, 'spread': {'american': '-110'}}
        if ml_open is not None:
            out['open'] = {'moneyLine': {'american': ml_open}}
        return out
    c, o = close or (None, None), open_ or (None, None)
    return {'provider': {'name': name}, 'homeTeamOdds': side(c[0], o[0]), 'awayTeamOdds': side(c[1], o[1])}


def test_the_close_and_open_are_read_from_espns_objects_with_the_margin_out():
    got = closing.espn_close({'items': [item('DraftKings', ('+124', '-148'), ('+121', '-145'))]})
    assert got['provider'] == 'DraftKings' and (got['close_home'], got['close_away']) == (124.0, -148.0)
    h, a = 100 / 224, 148 / 248
    assert got['close_prob'] == round(h / (h + a), 4)
    assert (got['open_home'], got['open_away']) == (121.0, -145.0) and 0 < got['open_prob'] < 1


def test_the_picks_own_book_is_preferred_whatever_its_spelling():
    odds = {'items': [item('Caesars', ('+110', '-130')), item('DraftKings', ('+124', '-148'))]}
    assert closing.espn_close(odds, 'Draft Kings')['provider'] == 'DraftKings'
    assert closing.espn_close(odds)['provider'] == 'Caesars'  # no book named: the first listed


def test_live_markets_projection_sites_and_items_without_a_close_are_skipped():
    odds = {'items': [item('DraftKings - Live Odds', ('+300', '-400')), item('numberfire', ('+101', '-120')),
                      item('ESPN BET'), item('FanDuel', ('+130', '-150'))]}
    got = closing.espn_close(odds)
    assert got['provider'] == 'FanDuel' and 'open_prob' not in got  # no open moneyline: the close alone
    assert closing.espn_close({'items': [item('ESPN BET')]}) is None
    assert closing.espn_close({}) is None


def test_a_price_between_minus_and_plus_100_is_no_price():
    assert closing.espn_close({'items': [item('DraftKings', ('+50', '-148'))]}) is None


def test_closing_line_value_is_positive_when_the_market_moved_toward_the_pick():
    assert closing.clv(True, 0.40, 0.45) == pytest.approx(0.05)
    assert closing.clv(False, 0.40, 0.45) == pytest.approx(-0.05)
    assert closing.clv(False, 0.60, 0.55) == pytest.approx(0.05)


def pick(gid, start, home='AAA', away='BBB', picked='AAA', lock=0.5, prob=0.55, market=True):
    out = {'game_id': gid, 'start_utc': start, 'home': home, 'away': away, 'pick': picked,
           'pick_model': 'model_b', 'model_a': prob, 'model_b': prob}
    if market:
        out['market'] = {'home_prob': lock, 'book': 'DraftKings'}
    return out


def test_collect_reads_only_final_priced_games_without_a_close_oldest_first(tmp_path):
    path = tmp_path / 'closing' / '2026.json'
    picks = [pick('3', '2026-10-03T00:00:00Z'), pick('1', '2026-10-01T00:00:00Z'),
             pick('2', '2026-10-02T00:00:00Z', market=False), pick('4', '2026-10-04T00:00:00Z')]
    read_order = []

    def read(p):
        read_order.append(p['game_id'])
        return {'provider': 'DraftKings', 'close_prob': 0.6, 'close_home': -150.0, 'close_away': 130.0}

    assert closing.collect(picks, {'1', '2', '3'}, path, read, limit=5) == (2, 2)
    assert read_order == ['1', '3']  # 2 has no price, 4 is not final
    rows = json.loads(path.read_text(encoding='utf-8'))
    assert [r['game_id'] for r in rows] == ['1', '3'] and rows[0]['start_utc'] == '2026-10-01T00:00:00Z'
    read_order.clear()
    assert closing.collect(picks, {'1', '2', '3', '4'}, path, read, limit=5) == (1, 1)
    assert read_order == ['4']  # a close already kept is never read or written again


def test_collect_stops_at_its_limit_and_retries_a_game_it_could_not_read(tmp_path, capsys):
    path = tmp_path / 'c.json'
    picks = [pick(str(i), f'2026-10-0{i}T00:00:00Z') for i in range(1, 6)]

    def read(p):
        if p['game_id'] == '1':
            raise OSError('timed out')
        return None if p['game_id'] == '2' else {'provider': 'X', 'close_prob': 0.5}

    assert closing.collect(picks, {str(i) for i in range(1, 6)}, path, read, limit=3) == (1, 3)
    assert 'closing price for 1: not read: timed out' in capsys.readouterr().out
    assert set(closing.read_closes(path)) == {'3'}
    assert closing.collect(picks, {str(i) for i in range(1, 6)}, path, read, limit=3)[1] == 3  # 1 and 2 tried again


def test_nothing_is_written_when_no_close_is_found(tmp_path):
    path = tmp_path / 'c.json'
    assert closing.collect([pick('1', 's')], {'1'}, path, lambda p: None) == (0, 1)
    assert not path.exists()


def test_the_summary_counts_moves_and_scores_three_forecasts_on_the_same_games():
    picks = [pick('1', 's', picked='AAA', lock=0.50, prob=0.60), pick('2', 's', picked='BBB', lock=0.50, prob=0.40),
             pick('3', 's', picked='AAA', lock=0.50, prob=0.55), pick('4', 's', picked='AAA', lock=0.5)]
    picks[0]['model_a'] = 0.9  # only the pick's own model (Model B, 0.60) gives the loss below
    closes = {'1': {'close_prob': 0.55}, '2': {'close_prob': 0.55}, '3': {'close_prob': 0.50}}
    s = closing.summary(picks, closes, {'1': 1, '2': 0})
    assert (s['picks_with_close'], s['toward_model'], s['against_model'], s['no_move']) == (3, 1, 1, 1)
    assert s['mean_clv_points'] == pytest.approx(round(100 * (0.05 - 0.05 + 0) / 3, 2))
    assert s['graded_with_close'] == 2
    model = (-math.log(0.60) - math.log(1 - 0.40)) / 2
    close = (-math.log(0.55) - math.log(1 - 0.55)) / 2
    assert s['log_loss']['model'] == round(model, 4) and s['log_loss']['closing_price'] == round(close, 4)
    assert s['log_loss']['lock_price'] == round(-math.log(0.5), 4)


def test_an_empty_season_summarises_to_nothing():
    s = closing.summary([], {}, {})
    assert s['picks_with_close'] == 0 and s['mean_clv_points'] is None and s['log_loss']['model'] is None


def test_the_summary_file_says_what_the_number_is(tmp_path):
    out = closing.write_summary(tmp_path / 'r' / 'clv_2026.json', 'nhl', 2026, [], {}, {})
    on_disk = json.loads((tmp_path / 'r' / 'clv_2026.json').read_text(encoding='utf-8'))
    assert on_disk == out and on_disk['sport'] == 'nhl' and 'not a bet' in on_disk['note']


def test_the_nhl_finds_espns_event_by_both_clubs_in_the_leagues_codes():
    from src.sports.nhl import daily
    board = {'events': [{'id': '401', 'competitions': [{'competitors': [
        {'homeAway': 'home', 'team': {'abbreviation': 'TB'}}, {'homeAway': 'away', 'team': {'abbreviation': 'NJ'}}]}]}]}
    assert daily.espn_events(board) == {('TBL', 'NJD'): '401'}
    assert daily.espn_events({}) == {}


@pytest.mark.parametrize('sport', ['nhl', 'nba'])
def test_each_day_sport_collects_closes_after_grading(sport):
    text = (ROOT / 'src' / 'sports' / sport / 'daily.py').read_text(encoding='utf-8')
    assert "after_save.guarded('closing prices', write_closing)" in text
    assert text.index("after_save.guarded('grading', write_grades)") < text.index("after_save.guarded('closing prices'")
    assert "PATHS.data / 'closing' / f'{season}.json'" in text and "f'clv_{season}.json'" in text
    workflow = (ROOT / '.github' / 'workflows' / f'{sport}-daily.yml').read_text(encoding='utf-8')
    assert f'git add data/{sport}' in workflow and f'git add results/{sport}' in workflow


# --- the page (src/core/accuracy.js clvHtml) ------------------------------------------------------

def clv_html(data, sport='nhl'):
    import re
    import shutil
    import subprocess

    from tests.optional import require_tool
    require_tool('node')
    js = (ROOT / 'src' / 'core' / 'accuracy.js').read_text(encoding='utf-8')
    fn = re.search(r'function clvHtml\(c, sport\)\{.*?\n\}', js, re.S)
    assert fn, 'clvHtml is not findable -- re-anchor this guard'
    code = fn.group(0) + f'\nconsole.log(JSON.stringify(clvHtml({json.dumps(data)}, {json.dumps(sport)})));'
    r = subprocess.run([shutil.which('node'), '-e', code], capture_output=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_the_page_says_nothing_until_a_pick_has_a_close():
    assert clv_html(None) == ''
    assert clv_html({'picks_with_close': 0}) == ''


def test_the_page_says_which_way_the_market_moved_and_scores_the_three_forecasts():
    data = {'picks_with_close': 12, 'mean_clv_points': -0.08, 'toward_model': 3, 'against_model': 4, 'no_move': 5,
            'graded_with_close': 10, 'log_loss': {'model': 0.6512, 'lock_price': 0.6601, 'closing_price': 0.6588}}
    html = clv_html(data, 'nba')
    assert 'class="nba-lede"' in html
    assert 'toward the picked side <b>3</b> times, away from it <b>4</b>, and not at all <b>5</b>, over 12 picks' in html
    assert '<b>&minus;0.08</b> points' in html and 'never a bet' in html
    assert '<td class="num">0.6512</td>' in html and '<td class="num">0.6588</td>' in html
    assert '+0.07' in clv_html({**data, 'mean_clv_points': 0.07})


def test_no_table_until_a_game_with_a_close_is_graded():
    html = clv_html({'picks_with_close': 1, 'mean_clv_points': 0.5, 'toward_model': 1, 'against_model': 0,
                     'no_move': 0, 'graded_with_close': 0, 'log_loss': {}})
    assert '<table' not in html and 'over 1 pick with' in html


@pytest.mark.parametrize('sport, data', [('nhl', 'DATA'), ('nba', 'BD')])
def test_both_season_accuracy_pages_show_it_after_the_forward_test(sport, data):
    js = (ROOT / 'src' / 'sports' / sport / 'pages' / f'{sport}.js').read_text(encoding='utf-8')
    assert f"${{forwardHtml({data}.forward, '{sport}')}}\n    ${{clvHtml({data}.clv, '{sport}')}}" in js
    site = (ROOT / 'src' / 'sports' / sport / 'site.py').read_text(encoding='utf-8')
    assert "'clv': " in site and "f'clv_{season}.json'" in site
