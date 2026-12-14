"""The day boards' "Why" list (Stage 119 item 61): the lead model's pick in
parts, drawn by src/core/day_board.js partsHtml from what the site sends."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from tests.optional import require_tool

ROOT = Path(__file__).resolve().parents[1]
BOARD = (ROOT / 'src' / 'core' / 'day_board.js').read_text(encoding='utf-8').replace('\r\n', '\n')
ESCAPE = (ROOT / 'src' / 'core' / 'escape.js').read_text(encoding='utf-8').replace('\r\n', '\n')
NHL = (ROOT / 'src' / 'sports' / 'nhl' / 'pages' / 'nhl.js').read_text(encoding='utf-8').replace('\r\n', '\n')
NBA = (ROOT / 'src' / 'sports' / 'nba' / 'pages' / 'nba.js').read_text(encoding='utf-8').replace('\r\n', '\n')
G = {'home': 'MTL', 'away': 'ANA'}


def fn(src: str, name: str) -> str:
    return re.search(rf'^function {name}\(.*?\n\}}\n', src, re.S | re.M).group(0)


def parts_html(parts: object, label_src: str = NHL, home_word: str = 'home ice') -> str:
    code = (ESCAPE + fn(BOARD, 'partsHtml') + fn(label_src, 'partLabel')
            + f'process.stdout.write(JSON.stringify(partsHtml({json.dumps(parts)}, {json.dumps(G)}, partLabel, '
            + f'{json.dumps(home_word)})));')
    out = subprocess.run([require_tool('node'), '-e', code], capture_output=True, text=True, encoding='utf-8', check=True)
    return json.loads(out.stdout)


PARTS = {'base': 0.2, 'terms': {'goal_matchup': 0.35, 'shot_matchup': -0.12, 'goalie_matchup_2000': 0.0,
                                 'market_logit': 0.05}}


def test_the_summary_says_the_chance_the_parts_add_up_to() -> None:
    html = parts_html(PARTS)
    # 0.2 + 0.35 - 0.12 + 0 + 0.05 = 0.48 -> 61.8%
    assert '<summary>Why MTL 62%</summary>' in html
    assert 'Starting point, home ice and two average teams: MTL 55%.' in html


def test_the_biggest_reason_comes_first_and_each_says_its_way() -> None:
    html = parts_html(PARTS)
    labels = re.findall(r'<span class="parts-label">([^<]+)</span>', html)
    assert labels == ['Goal rating', 'Shot rating', 'Betting market', 'Goalies']
    assert 'toward MTL; alone, MTL 63%' in html
    assert 'toward ANA; alone, MTL 52%' in html
    assert 'toward neither side' in html


def test_a_reason_toward_the_away_side_draws_its_bar_on_the_away_side() -> None:
    html = parts_html({'base': 0.0, 'terms': {'shot_matchup': -1.0, 'goal_matchup': 0.5}})
    assert '<span class="parts-fill away" style="width:50%">' in html
    assert '<span class="parts-fill home" style="width:25%">' in html
    assert '<summary>Why ANA 62%</summary>' in html


def test_the_note_says_the_alone_figures_do_not_add_up() -> None:
    assert 'so those do not add up' in parts_html(PARTS)


@pytest.mark.parametrize('parts', [None, {}, {'base': 0.1}, {'base': 0.1, 'terms': {}}])
def test_a_pick_saved_without_parts_shows_nothing(parts: object) -> None:
    assert parts_html(parts) == ''


def test_the_nba_names_its_own_features_and_home_court() -> None:
    html = parts_html({'base': 0.1, 'terms': {'availability_matchup': -0.2, 'point_matchup': 0.4}}, NBA, 'home court')
    assert re.findall(r'<span class="parts-label">([^<]+)</span>', html) == ['Points rating', 'Who&#39;s playing']
    assert 'home court and two average teams' in html


def test_both_boards_draw_it_on_the_picked_card() -> None:
    assert "${partsHtml(p.parts, g, partLabel, 'home ice')}" in NHL
    assert "${partsHtml(p.parts, g, partLabel, 'home court')}" in NBA


@pytest.mark.parametrize('sport', ['nhl', 'nba'])
def test_the_site_sends_the_lead_models_parts(sport: str) -> None:
    import importlib
    site = importlib.import_module(f'src.sports.{sport}.site')
    a, b = {'base': 0.1, 'terms': {'x': 0.2}}, {'base': 0.3, 'terms': {'x': -0.1}}
    p = {'game_id': '1', 'home': 'MTL' if sport == 'nhl' else 'NY', 'away': 'ANA' if sport == 'nhl' else 'CHA',
         'pick': 'MTL', 'pick_model': 'model_b', 'model_a': 0.57, 'model_b': 0.6, 'parts': {'model_a': a, 'model_b': b}}
    assert site.slim_pick(p, {})['parts'] == b
    assert site.slim_pick({**p, 'pick_model': 'model_a'}, {})['parts'] == a
    assert site.slim_pick({k: v for k, v in p.items() if k != 'parts'}, {})['parts'] is None
