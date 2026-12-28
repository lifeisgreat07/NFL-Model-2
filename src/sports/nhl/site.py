"""The NHL's pages (Stage 57): one self-contained HTML file, built from the
NHL's own files and nothing of the NFL's but the shared stylesheet.

What it reads, all under the NHL's folders (`src.core.sport.sport_paths`):

- `predictions/nhl/<season>/*.json`: the saved picks, one per game;
- `results/nhl/graded_<season>.json`, `drift_<season>.json`,
  `standings_<season>.json`, `schedule_<season>.json`,
  `ratings_<season>.json`: what the daily run writes;
- `experiments/nhl/stage56/results/confirmation.json`: the backtest's
  answers;
- `data/nhl/drift_baseline.json`: the drift check's registered rule;

and `src/sports/nhl/pages/changes.json`, the What's Changed page's entries.

A missing results file is not an error: the page says what it has not got
yet (the standings before the first run that saves picks, say). A missing
schedule is: the board is built on it.

The template is `src/sports/nhl/pages/` (`page.html`, `body.html`,
`nhl.css`, `nhl.js`); the shared stylesheet is the NFL board's own (`src/dashboard/styles.css`)
until Stage 53 moves it to the shared shell, so the two boards look alike.

Run by hand: python -m src.sports.nhl.site --out site/nhl/index.html
"""
from __future__ import annotations

import argparse
import csv
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.core import colour, columns, page_render, pick_proof
from src.core.page_fill import (
    ACCURACY_JS,
    DAY_BOARD_JS,
    ESCAPE_JS,
    FAVS_JS,
    PREFS_JS,
    ROUTES_JS,
    font_faces_css,
    safe_json,
)
from src.core.sport import sport_paths
from src.sports.nhl import colours, teams
from src.sports.nhl.schedule import current_season

ROOT = Path(__file__).resolve().parents[3]
PATHS = sport_paths('nhl')
TEMPLATE = Path(__file__).resolve().parent / 'pages'
SHARED_STYLES = ROOT / 'src' / 'dashboard' / 'styles.css'
FONT_DIR = ROOT / 'assets' / 'fonts'

Json = Any


def _read(path: Path) -> Json:
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else None


def _hex(rgb: tuple[float, float, float]) -> str:
    return '#' + ''.join(f'{max(0, min(255, round(c))):02X}' for c in rgb)


def bar_colours(away: str, home: str) -> list[str]:
    """The two colours a game's bar draws, pushed apart when they are close,
    as the NFL board does (`src.core.colour.matchup_push`)."""
    a, h = colours.TEAM_COLOUR.get(away, '#8A93A8'), colours.TEAM_COLOUR.get(home, '#8A93A8')
    pa, ph = colour.matchup_push(a, h)
    return [_hex(pa), _hex(ph)]


def shots(season: int) -> dict[str, list[int]]:
    """Stage 119 item 62: each finished game's shots on goal, [away, home], from the box scores the daily run
    keeps (data/nhl/history/boxscores_<season>.csv). The board sets them beside a graded game's result."""
    path = PATHS.data / 'history' / f'boxscores_{season}.csv'
    if not path.exists():
        return {}
    out: dict[str, list[int]] = {}
    with path.open(encoding='utf-8', newline='') as fh:
        for r in csv.DictReader(fh):
            try:
                out[str(r['game_id'])] = [int(r['away_sog']), int(r['home_sog'])]
            except (KeyError, TypeError, ValueError):
                continue
    return out


def slim_game(g: Json) -> dict[str, Any]:
    return {'id': g['game_id'], 'day': g['slate'], 'start': g['start_utc'], 'home': g['home'], 'away': g['away'],
            'status': g['status'], 'type': g.get('game_type'), 'hs': g.get('home_score'), 'as': g.get('away_score'),
            'lp': g.get('last_period')}


def slim_goalie(note: Json) -> dict[str, Any]:
    """A pick's goalie for the page: name, status and basis, and the rule's reason when the rule named
    him (Stage 113), so a pick saved before the rule is shown exactly as before."""
    out = {k: note.get(k) for k in ('name', 'status', 'basis')}
    if note.get('rule'):
        out['rule'] = note['rule']
    return out


def slim_pick(p: Json, graded: dict[str, str]) -> dict[str, Any]:
    market = p.get('market')
    out: dict[str, Any] = {
        'a': p.get('model_a'), 'b': p.get('model_b'), 'pick': p.get('pick'), 'by': p.get('pick_model'),
        'saved': p.get('saved_utc'), 'result': graded.get(p['game_id'], 'pending'),
        # Stage 119 item 61: the lead model's pick in parts, when the pick was saved with them.
        'parts': (p.get('parts') or {}).get(p.get('pick_model') or 'model_a'),
        'colours': bar_colours(p['away'], p['home']),
        'goalies': {side: slim_goalie((p.get('goalies') or {}).get(side, {})) for side in ('home', 'away')},
    }
    if market:
        out['market'] = {'book': market.get('book'), 'hp': market.get('home_price'), 'ap': market.get('away_price'),
                         'prob': market.get('home_prob')}
    return out


def payload(season: int, now: datetime) -> dict[str, Any]:
    sched = _read(PATHS.results / f'schedule_{season}.json')
    if sched is None:
        raise FileNotFoundError(f'no schedule for {season}: the daily run writes it (results/nhl/schedule_{season}.json)')
    if not sched.get('games'):
        # Stage 91 item 4 (audit 7, R2): an empty schedule would publish a board with no games and every grade gone.
        raise ValueError(f'results/nhl/schedule_{season}.json has no games; refusing to build a board from it')
    graded_rows = _read(PATHS.results / f'graded_{season}.json') or []
    graded = {str(r['game_id']): r['result'] for r in graded_rows}
    picks: dict[str, dict[str, Any]] = {}
    folder = PATHS.predictions / str(season)
    for path in sorted(folder.glob('*.json')) if folder.exists() else []:
        p = json.loads(path.read_text(encoding='utf-8'))
        picks[p['game_id']] = slim_pick(p, graded)
    confirmation = _read(PATHS.experiments / 'stage56' / 'results' / 'confirmation.json')
    return {
        'season': season,
        'built_utc': now.strftime('%Y-%m-%dT%H:%M:%SZ'),
        'schedule_as_of': sched.get('as_of'),
        'games': [slim_game(g) for g in sched['games'] if g.get('game_type') in ('regular', 'playoff')],
        'picks': picks,
        'shots': {gid: v for gid, v in shots(season).items() if gid in picks},
        # Stage 68 item 20: when each pick file reached the public history.
        'proof': pick_proof.proof(folder) if folder.exists() else {},
        'teams': {abbr: {'name': name, 'logo': colours.LOGO.format(abbr=abbr, theme='dark'),
                         'logo_light': colours.LOGO.format(abbr=abbr, theme='light')}
                  for abbr, name in teams.NAMES.items()},
        'standings': _read(PATHS.results / f'standings_{season}.json'),
        'ratings': _read(PATHS.results / f'ratings_{season}.json'),
        'drift': _read(PATHS.results / f'drift_{season}.json'),
        'drift_rule': _read(PATHS.data / 'drift_baseline.json'),
        # Stage 85 item 3: the baseline's season-to-season spread (src/sports/nhl/season_spread.py).
        'spread': _read(PATHS.experiments / 'stage56' / 'results' / 'model_a_by_season.json'),
        # Stage 84 item 2: the registered forward test (src/core/forward_test.py).
        'forward': _read(PATHS.results / f'forward_{season}.json'),
        # Stage 114: closing line value (src/core/closing.py); absent until the daily run first writes it.
        'clv': _read(PATHS.results / f'clv_{season}.json'),
        # Stage 84 item 4: Stage 56's M2 on the live season (src/sports/nhl/m2.py).
        'm2': _read(PATHS.results / f'm2_{season}.json'),
        'backtest': confirmation,
        # The tuning grid, for Methodology's grid-edge note (Stage 68 item 26).
        'tuning': _read(PATHS.experiments / 'stage56' / 'results' / 'tuning.json'),
        'changes': json.loads((TEMPLATE / 'changes.json').read_text(encoding='utf-8')),
    }






#: The parts page.html includes that live outside pages/: the shared stylesheet and the scripts the NHL and NBA
#: share. Every other part is the file of that name in pages/.
SHARED_PARTS = {'styles.css': SHARED_STYLES, 'escape.js': ESCAPE_JS, 'routes.js': ROUTES_JS,
                'accuracy.js': ACCURACY_JS, 'favs.js': FAVS_JS, 'prefs.js': PREFS_JS, 'day_board.js': DAY_BOARD_JS}


def render(data: dict[str, Any]) -> str:
    """The page, by the renderer every page shares (Stage 87 item 3, src/core/page_render.py). The season's games
    and picks are written in columns (src/core/columns.py)."""
    data = columns.pack_board(data)
    return page_render.finish(page_render.assemble(TEMPLATE, SHARED_PARTS),
                              {'__FONT_FACES__': font_faces_css(), '__NHL_JSON__': safe_json(data)})


def main(argv: list[str] | None = None, now: datetime | None = None) -> int:
    ap = argparse.ArgumentParser(description='Build the NHL pages')
    ap.add_argument('--out', default='site/nhl/index.html')
    ap.add_argument('--season', type=int, default=None)
    args = ap.parse_args(argv)
    now = now or datetime.now(UTC)
    season = args.season if args.season is not None else current_season(now)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(payload(season, now)), encoding='utf-8')
    print(f'wrote {out} ({out.stat().st_size} bytes)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
