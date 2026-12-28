"""The method, hands on (Stage 119 item 68): src/dashboard/app_pages.js explainerHtml on the Methodology page.

A game of the latest locked week, Model A's pick taken apart into its saved parts (`why`, log-odds), a switch per
part, and the chance worked out again from the starting point plus the parts left on.

Run with: pytest tests/test_method_explainer.py -v
"""
from __future__ import annotations

import json
import math
import re
import subprocess
from pathlib import Path

from tests.optional import require_tool

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'src' / 'dashboard' / 'app_pages.js').read_text(encoding='utf-8').replace('\r\n', '\n')
BODY = (ROOT / 'src' / 'dashboard' / 'body.html').read_text(encoding='utf-8').replace('\r\n', '\n')
ESC = (ROOT / 'src' / 'core' / 'escape.js').read_text(encoding='utf-8')
CSS = (ROOT / 'src' / 'dashboard' / 'styles.css').read_text(encoding='utf-8').replace('\r\n', '\n')

WHY = {'off_matchup': 0.0952, 'def_matchup': 0.0325, 'qb_matchup': -0.4374, 'qb_change': -0.0}
GAME = {'away': 'MIN', 'home': 'NE', 'fbA_home': 45.76, 'why': WHY}


def run(weeks, js):
    code = (ESC + 'function stateHtml(k, t, x){ return `STATE ${t}`; }\n'
            + re.search(r'^const EXPLAIN_PARTS = .*?\]\];\n', APP, re.S | re.M).group(0)
            + ''.join(re.search(rf'^function {n}\(.*?\n\}}\n', APP, re.S | re.M).group(0)
                      for n in ('explainGames', 'explainChance', 'explainSide', 'explainerHtml'))
            + f'const weeks = {json.dumps(weeks)};\nconsole.log(JSON.stringify({js}));')
    r = subprocess.run([require_tool('node'), '-e', code], capture_output=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


WEEKS = {'2026_week13': {'season': 2026, 'week': 13, 'games': [{**GAME, 'home': 'OLD'}]},
         '2026_week14': {'season': 2026, 'week': 14, 'games': [GAME, {'away': 'X', 'home': 'Y', 'fbA_home': 50}]},
         '2026_week15': {'season': 2026, 'week': 15, 'preview': True, 'games': [GAME]}}
ALL_ON = {k: True for k in WHY}


def logit(p):
    return math.log(p / (1 - p))


def test_with_every_part_on_it_is_model_as_saved_pick():
    assert abs(run(WEEKS, f'explainChance({json.dumps(GAME)}, {json.dumps(ALL_ON)})') - 45.76) < 1e-9


def test_with_every_part_off_it_is_the_starting_point():
    start = logit(0.4576) - sum(WHY.values())
    got = run(WEEKS, f'explainChance({json.dumps(GAME)}, {{}})')
    assert abs(got - 100 / (1 + math.exp(-start))) < 1e-9


def test_switching_one_part_off_takes_just_that_part_away():
    on = {**ALL_ON, 'qb_matchup': False}
    got = run(WEEKS, f'explainChance({json.dumps(GAME)}, {json.dumps(on)})')
    assert abs(got - 100 / (1 + math.exp(-(logit(0.4576) + 0.4374)))) < 1e-9


def test_it_uses_the_latest_locked_week_never_a_preview_and_only_games_with_parts():
    got = run(WEEKS, 'explainGames()')
    assert got['week']['week'] == 14 and [g['home'] for g in got['games']] == ['NE']


def test_the_panel_names_the_game_the_parts_and_both_chances():
    html = run(WEEKS, f'explainerHtml(explainGames(), 0, {json.dumps({**ALL_ON, "qb_matchup": False})})')
    assert '<option value="0" selected>MIN at NE</option>' in html
    assert 'QB edge <span class="explain-val">toward MIN</span>' in html
    assert 'Offense edge <span class="explain-val">toward NE</span>' in html
    assert 'With every part off: <b>NE 53%</b>' in html and 'switched on: <b>NE 57%</b>' in html
    assert "Model A's saved pick" not in html
    full = run(WEEKS, f'explainerHtml(explainGames(), 0, {json.dumps(ALL_ON)})')
    assert "switched on: <b>MIN 54%</b>, Model A's saved pick." in full


def test_without_a_locked_week_it_says_so():
    assert run({}, 'explainerHtml(explainGames(), 0, {})').startswith('STATE No locked week')


def test_the_methodology_page_holds_it_and_draws_it_on_load():
    assert '<div class="method-block" id="method-try">' in BODY and '<div id="method-explainer"></div>' in BODY
    assert '\nrenderMethodExplainer();\n' in APP


def test_each_switch_is_a_24px_target():
    """The check box itself is the control the browser check measures (WCAG 2.5.8's 24 CSS px), not its row."""
    rule = re.search(r'^\.explain-part input\{([^}]*)\}', CSS, re.M)
    assert rule, 'no .explain-part input rule'
    decl = dict(d.strip().split(':', 1) for d in rule.group(1).split(';') if d.strip())
    for side in ('width', 'height'):
        assert side in decl and int(decl[side].strip().removesuffix('px')) >= 24, decl
