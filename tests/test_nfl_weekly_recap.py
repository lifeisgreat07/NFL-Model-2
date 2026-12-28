"""The NFL's weekly recap (Stage 122 item 71): src/sports/nfl/recap.py, its workflow and its place on
Season Accuracy.

Run with: pytest tests/test_nfl_weekly_recap.py -v
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from src.sports.nfl import recap
from tests.optional import require_tool

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / '.github' / 'workflows' / 'nfl-weekly-recap.yml'


def g(home, away, a, b, m, won):
    def mark(p):
        return None if p is None or won is None else int((p >= 0.5) == (won == 1))
    return {'home': home, 'away': away, 'model_a_home_win_prob': a, 'model_b_home_win_prob': b, 'market_prob_home': m,
            'actual_home_win': won, 'model_a_correct': mark(a), 'model_b_correct': mark(b), 'market_correct': mark(m)}


WEEK12 = [g('KC', 'DEN', 0.7, 0.72, 0.7, 1), g('NE', 'MIN', 0.4, 0.45, 0.4, 0)]
WEEK13 = [g('LA', 'KC', 0.54, 0.42, 0.43, 0),    # B: KC 58, right, with the market
          g('BUF', 'MIA', 0.8, 0.81, 0.75, 0),   # B: BUF 81, wrong: the most confident miss
          g('SF', 'SEA', 0.6, 0.55, 0.45, 1),    # B: SF 55 against the market (SEA), right
          g('NYJ', 'NE', 0.3, 0.35, 0.55, 1)]    # B: NE 65 against the market (NYJ), wrong


def results(tmp_path):
    for w, rows in ((12, WEEK12), (13, WEEK13), (14, [])):
        (tmp_path / f'2026_week{w}_graded.json').write_text(json.dumps(rows), encoding='utf-8')
    return tmp_path


def test_the_facts_are_the_latest_week_with_games(tmp_path):
    f = recap.facts(2026, results(tmp_path))
    assert f['week'] == 13 and f['games'] == 4
    assert f['this_week']['Model B'] == {'right': 2, 'wrong': 2}
    assert f['season_to_date']['Model B'] == {'right': 4, 'wrong': 2}
    assert f['most_confident_miss'] == {'game': 'MIA at BUF', 'pick': 'BUF', 'chance': 81, 'right': False, 'market_side': 'BUF'}
    assert f['against_the_market'] == {'picks': 2, 'right': 1}
    assert f['boldest_right_call']['pick'] == 'SF' and f['boldest_right_call']['chance'] == 55
    assert recap.facts(2025, tmp_path) is None


def test_a_recap_with_only_the_facts_numbers_passes(tmp_path):
    f = recap.facts(2026, results(tmp_path))
    text = ('Week 13 of 2026: Model B went 2-2 (50%) and is 4-2 for the season (67%). Its most confident miss was '
            'BUF at 81%. Against the market it went 1 for 2, with SF at 55% the boldest call that came in.')
    assert recap.check(text, f) == []


def test_an_invented_number_is_refused(tmp_path):
    f = recap.facts(2026, results(tmp_path))
    assert recap.check('Model B went 8-7 this week.', f) == ['numbers the week\'s facts do not hold: 7, 8']


def test_betting_words_links_and_length_are_refused(tmp_path):
    f = recap.facts(2026, results(tmp_path))
    assert any('betting language' in p for p in recap.check('A great bet on BUF.', f))
    assert any('link' in p for p in recap.check('See https://example.com for more.', f))
    assert any('@ mention' in p for p in recap.check('Thanks @someone.', f))
    assert any('limit' in p for p in recap.check('word ' * 400, f))
    assert recap.check('', f)[0] == 'the recap is empty'


def test_publish_and_the_page_read_the_newest(tmp_path):
    f = recap.facts(2026, results(tmp_path))
    path = recap.publish('First paragraph.\n\nSecond paragraph.', f, tmp_path)
    assert path.name == '2026_week13.md'
    recap.publish('Older.', dict(f, week=9), tmp_path)
    assert recap.latest(tmp_path) == {'season': 2026, 'week': 13, 'paragraphs': ['First paragraph.', 'Second paragraph.']}
    assert recap.latest(tmp_path / 'none') is None


def test_the_cli_refuses_and_publishes_nothing(tmp_path, monkeypatch):
    f = recap.facts(2026, results(tmp_path))
    (tmp_path / 'facts.json').write_text(json.dumps(f), encoding='utf-8')
    (tmp_path / 'recap.md').write_text('Model B went 9-0.', encoding='utf-8')
    monkeypatch.setattr(recap, 'RESULTS_DIR', tmp_path)
    assert recap.main(['publish', '--facts', str(tmp_path / 'facts.json'), '--recap', str(tmp_path / 'recap.md')]) == 1
    assert not (tmp_path / 'recaps').exists()


def job(name):
    """One job's text from the workflow."""
    text = WF.read_text(encoding='utf-8').replace('\r\n', '\n')
    return re.search(rf'^  {name}:\n(?:(?:    .*)?\n)+', text.split('\njobs:\n', 1)[1], re.M).group(0)


def test_no_model_holds_a_write_token():
    write, publish = job('write'), job('publish')
    assert re.search(r'^    permissions:\n((?:      .*\n)+)', write, re.M).group(1) == '      contents: read\n'
    assert 'uses: anthropics/claude-code-action@' in write
    assert 'claude-code-action' not in publish
    assert '--allowedTools "Read,Write"' in write
    assert 'run: python -m src.sports.nfl.recap publish' in publish


def test_the_check_reads_facts_no_model_could_have_changed():
    """The agent can write to the folder its facts are in, so the publishing job rebuilds them after the download and
    before the check."""
    publish = job('publish')
    fetch = publish.index('uses: actions/download-artifact@')
    rebuild = publish.index('run: python -m src.sports.nfl.recap facts --season')
    check = publish.index('run: python -m src.sports.nfl.recap publish')
    assert fetch < rebuild < check
    out = re.search(r'recap facts .*--out "([^"]+)"', publish).group(1)
    assert f'--facts "{out}"' in publish


def test_the_page_shows_it_escaped():
    app = (ROOT / 'src' / 'dashboard' / 'app_accuracy.js').read_text(encoding='utf-8').replace('\r\n', '\n')
    fn = re.search(r'^function recapHtml\(r\)\{.*?\n\}\n', app, re.S | re.M).group(0)
    esc = "function escapeHtml(s){return String(s).replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',\"'\":'&#39;'}[c]));}\n"
    r = subprocess.run([require_tool('node'), '-e', esc + fn + 'console.log(JSON.stringify(recapHtml({week: 13, paragraphs: ["A <b>bold</b> week.", "Two."]})));'],
                       capture_output=True, encoding='utf-8')
    out = json.loads(r.stdout)
    assert 'Week 13 in brief' in out and '&lt;b&gt;bold&lt;/b&gt;' in out and out.count('<p>') == 2
    assert "  el.insertAdjacentHTML('afterbegin', recapHtml(accuracy.recap));\n" in app
    src = (ROOT / 'src' / 'sports' / 'nfl' / 'generate_dashboard.py').read_text(encoding='utf-8')
    assert "accuracy_js['recap'] = recap.latest()" in src
