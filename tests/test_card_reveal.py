"""
Stage 75 item 3 (the 2026-10-13 UI/UX audit): an opened card is brought on
screen, and the NFL phone card does not repeat its row's header.

tests/browser/check_card_reveal.py measures it on the NFL page and the NHL's
sample page. The NBA has no card until opening night, so this holds the
source: every board's row handler calls revealOpened on open, revealOpened
asks for the nearest scroll, and the stylesheet keeps the cards' scroll
margin and hides the phone card's repeated header.

Run with: pytest tests/test_card_reveal.py -v
"""
import json
import subprocess
from pathlib import Path

import pytest

from src.core.template_parts import APP_SCRIPT
from tests.optional import require_tool
from tests.page_script import day_script

REPO = Path(__file__).resolve().parents[1]
BOARDS = {
    'nfl': APP_SCRIPT,
    'nhl': REPO / 'src' / 'sports' / 'nhl' / 'pages' / 'nhl.js',
    'nba': REPO / 'src' / 'sports' / 'nba' / 'pages' / 'nba.js',
}
STYLES = (REPO / 'src' / 'dashboard' / 'styles.css').read_text(encoding='utf-8')


@pytest.mark.parametrize('sport', sorted(BOARDS))
def test_opening_a_row_reveals_its_card(sport):
    src = (day_script(sport) if sport in ('nhl', 'nba') else BOARDS[sport].read_text(encoding='utf-8'))
    assert src.count('if(open) revealOpened(card);') == 1, sport
    helper = src[src.index('function revealOpened(panel){'):]
    helper = helper[:helper.index('\n}\n')]
    assert "panel.scrollIntoView({block: 'nearest', behavior: still ? 'auto' : 'smooth'});" in helper, sport
    assert "prefers-reduced-motion: reduce" in helper, sport


@pytest.mark.parametrize('sheet, selector', [
    ('src/dashboard/styles.css', '.game-card.nfl-collapsible'),
    ('src/sports/nhl/pages/nhl.css', '.nhl-row-detail'),
    ('src/sports/nba/pages/nba.css', '.nba-row-detail'),
])
def test_the_cards_clear_the_top_bar_and_the_bottom_nav(sheet, selector):
    css = (REPO / sheet).read_text(encoding='utf-8')
    assert f'{selector}{{scroll-margin:76px 0 calc(88px + var(--safe-bottom));}}' in css


@pytest.mark.parametrize('sport', ['nhl', 'nba', 'mlb'])
def test_a_day_boards_card_keeps_a_margin_on_a_desktop(sport):
    """Without one the revealed card ends exactly on the window's edge. The phone's larger margin comes later and wins."""
    css = (REPO / 'src' / 'sports' / sport / 'pages' / f'{sport}.css').read_text(encoding='utf-8')
    desktop = f'.{sport}-row-detail{{padding:0 0 var(--s3); scroll-margin:var(--s5) 0;}}'
    assert css.index(desktop) < css.index(f'.{sport}-row-detail{{scroll-margin:76px 0 ')


def test_the_nfl_phone_card_drops_the_rows_header():
    assert '#game-grid .game-card.nfl-collapsible > .matchup-header{display:none;}' in STYLES


def test_the_browser_check_runs():
    wf = (REPO / '.github' / 'workflows' / 'browser-checks.yml').read_text(encoding='utf-8')
    assert 'python tests/browser/check_card_reveal.py --self-test' in wf
    assert 'python tests/browser/check_card_reveal.py index.html "$RUNNER_TEMP/states/nhl.html"' in wf


@pytest.mark.parametrize('fonts, reader_scrolls, want', [
    ('loaded', False, [['nearest', 'smooth']]),                       # a tap: one glide
    ('loading', False, [['nearest', 'auto'], ['nearest', None]]),     # arriving by a link: a jump, then once more
    ('loading', True, [['nearest', 'auto']]),                         # the reader has moved on: left alone
], ids=['a tap', 'arriving', 'arriving, then scrolled'])
def test_a_card_opened_while_the_fonts_load_is_revealed_again(fonts, reader_scrolls, want):
    """A game's own address opens its card before the web fonts are in; their arrival moved the card off the screen."""
    src = (REPO / 'src' / 'core' / 'day_board.js').read_text(encoding='utf-8').replace('\r\n', '\n')
    fn = src[src.index('function revealOpened(panel){'):]
    fn = fn[:fn.index('\n}\n') + 3]
    js = f"""
const calls = [];
const heard = {{}};
const window = {{scrollY: 40, matchMedia: () => ({{matches: false}}), addEventListener: (t, f) => {{ heard[t] = f; }}}}, matchMedia = window.matchMedia;
let arrive;
const document = {{fonts: {{status: '{fonts}', ready: new Promise(r => {{ arrive = r; }})}}}};
const panel = {{isConnected: true, scrollIntoView: o => calls.push([o.block, o.behavior || null])}};
{fn}
revealOpened(panel);
window.scrollY = 41;  // the page moves itself by a pixel as the text settles: not the reader
if({json.dumps(reader_scrolls)}) heard.wheel();
arrive();
setTimeout(() => console.log(JSON.stringify(calls)), 5);
"""
    r = subprocess.run([require_tool('node'), '-e', js], capture_output=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == want
