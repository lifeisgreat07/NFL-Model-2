"""Golden page rebuilds (Stage 117 item 33).

The NHL and NBA pages are rebuilt from a frozen week of real data and
compared, byte for byte, with the page that week built when the golden
files were last written. Every other page test checks one thing it knows
to look for; none would notice a refactor of the shared renderer, a
payload field renamed on one side, or a template part dropped, that it did
not know to look for. Here any change to what a visitor is sent shows up,
and a deliberate change is one command and a diff a reviewer can read.

The frozen inputs live in tests/golden/<sport>/root/, laid out as the
repository is (results/, predictions/, data/, experiments/), trimmed to the
week of 2026-12-07 so they stay small: that week's games, grades and saved
picks, the season files the page reads whole, and the history CSVs cut to a
few games a season. The build runs at a fixed clock, with the font faces
and the commit-history proof left out (both read things outside the
snapshot: the font files and git log).

    python -m tests.golden_pages --update     # rewrite payload.json and page.html
    python -m tests.golden_pages --snapshot   # re-take the frozen week from the live files, then --update

tests/test_golden_pages.py holds the comparison.
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import io
import json
import shutil
import sys
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = Path(__file__).resolve().parent / 'golden'
SPORTS = ('nhl', 'nba')
FIXED_NOW = datetime(2026, 12, 13, 15, 0, tzinfo=UTC)
SEASON = 2026
WEEK = ('2026-12-07', '2026-12-13')
HISTORY_ROWS = 25
FONTS = '/* font faces left out of the golden page */'
PAYLOAD = '{"golden": "the payload is in payload.json"}'

#: The files each page reads whole, copied as they are (relative to the repository root).
WHOLE = {
    'nhl': [f'results/nhl/{n}_{SEASON}.json' for n in ('drift', 'forward', 'm2', 'ratings', 'standings')]
    + ['data/nhl/drift_baseline.json']
    + [f'experiments/nhl/stage56/results/{n}.json' for n in ('confirmation', 'tuning', 'model_a_by_season')],
    'nba': [f'results/nba/{n}_{SEASON}.json' for n in ('drift', 'forward', 'm2', 'ratings', 'standings')]
    + ['data/nba/drift_baseline.json', 'experiments/nba/stage61/registry.json', 'experiments/nba/stage65/registry.json']
    + [f'experiments/nba/stage61/results/{n}.json' for n in ('confirmation', 'tuning', 'model_a_by_season')],
}


def _site(sport: str) -> Any:
    if sport == 'nhl':
        from src.sports.nhl import site
    else:
        from src.sports.nba import site
    return site


def root_of(sport: str) -> Path:
    return GOLDEN / sport / 'root'


def _copy(src: Path, dest: Path) -> None:
    if src.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + '\n', encoding='utf-8')


def _trim_csv(src: Path, dest: Path, keep: set[str] | None) -> set[str]:
    """Copy a history CSV keeping the first HISTORY_ROWS games (or the rows of
    the games in `keep`); returns the game ids kept."""
    with src.open(encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        fields = list(reader.fieldnames or [])
        rows = list(reader)
    if keep is None:
        keep = {r['game_id'] for r in rows[:HISTORY_ROWS]}
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=fields, lineterminator='\n')
    w.writeheader()
    w.writerows(r for r in rows if r['game_id'] in keep)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(out.getvalue(), encoding='utf-8')
    return keep


def snapshot(sport: str) -> Path:
    """Take the frozen week from the repository's live files."""
    dest = root_of(sport)
    if dest.exists():
        shutil.rmtree(dest)
    sched = json.loads((ROOT / f'results/{sport}/schedule_{SEASON}.json').read_text(encoding='utf-8'))
    games = [g for g in sched['games'] if WEEK[0] <= g['slate'] <= WEEK[1]]
    if not games:
        raise SystemExit(f'{sport}: no games in {WEEK[0]}..{WEEK[1]} to freeze')
    ids = {str(g['game_id']) for g in games}
    _write_json(dest / f'results/{sport}/schedule_{SEASON}.json', dict(sched, games=games))
    graded = json.loads((ROOT / f'results/{sport}/graded_{SEASON}.json').read_text(encoding='utf-8'))
    _write_json(dest / f'results/{sport}/graded_{SEASON}.json', [r for r in graded if str(r['game_id']) in ids])
    for path in sorted((ROOT / f'predictions/{sport}/{SEASON}').glob('*.json')):
        if str(json.loads(path.read_text(encoding='utf-8'))['game_id']) in ids:
            _copy(path, dest / f'predictions/{sport}/{SEASON}' / path.name)
    for rel in WHOLE[sport]:
        _copy(ROOT / rel, dest / rel)
    if sport == 'nba':
        reg = json.loads((ROOT / 'experiments/nba/stage61/registry.json').read_text(encoding='utf-8'))['protocol']
        for season in range(reg['training_from_season'], reg['confirmation_seasons'][-1] + 1):
            hist = ROOT / 'data/nba/history'
            kept = _trim_csv(hist / f'games_{season}.csv', dest / f'data/nba/history/games_{season}.csv', None)
            _trim_csv(hist / f'market_{season}.csv', dest / f'data/nba/history/market_{season}.csv', kept)
    return dest


@contextlib.contextmanager
def frozen(sport: str) -> Iterator[Any]:
    """The sport's site module reading the frozen week, with no fonts and no git proof."""
    from src.core import pick_proof
    from src.core.sport import SportPaths
    site = _site(sport)
    saved = (site.PATHS, site.font_faces_css, pick_proof.proof)
    site.PATHS = SportPaths(sport, root=root_of(sport))
    site.font_faces_css = lambda: FONTS
    pick_proof.proof = lambda folder: {}
    try:
        yield site
    finally:
        site.PATHS, site.font_faces_css, pick_proof.proof = saved


def build(sport: str) -> tuple[dict[str, Any], str]:
    """The payload and the page the frozen week builds now. The page is kept
    with the payload taken out (it is in payload.json, one field a line), so
    a change to the data and a change to the page each show up in one file."""
    from src.core.columns import pack_board
    with frozen(sport) as site:
        data = site.payload(SEASON, FIXED_NOW) if sport == 'nhl' else site.payload(FIXED_NOW)
        page = site.render(data)
        # The page carries the games and picks in columns (src/core/columns.py); payload.json keeps them in full.
        embedded = site.safe_json(pack_board(data) if sport == 'nhl' else dict(data, board=pack_board(data['board'])))
        if page.count(embedded) != 1:
            raise AssertionError(f'{sport}: the payload is not embedded exactly once in the page')
        return data, page.replace(embedded, PAYLOAD)


def golden(sport: str) -> tuple[dict[str, Any], str]:
    folder = GOLDEN / sport
    return (json.loads((folder / 'payload.json').read_text(encoding='utf-8')),
            (folder / 'page.html').read_text(encoding='utf-8'))


def update(sport: str) -> None:
    data, page = build(sport)
    _write_json(GOLDEN / sport / 'payload.json', data)
    (GOLDEN / sport / 'page.html').write_text(page, encoding='utf-8', newline='\n')


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description='Rebuild the golden NHL and NBA pages')
    ap.add_argument('--update', action='store_true', help='rewrite payload.json and page.html from the frozen week')
    ap.add_argument('--snapshot', action='store_true', help='re-take the frozen week from the live files first')
    ap.add_argument('--sport', choices=SPORTS, action='append', default=None)
    args = ap.parse_args(argv)
    if not (args.update or args.snapshot):
        ap.error('nothing to do: pass --update, or --snapshot to re-take the week first')
    for sport in args.sport or SPORTS:
        if args.snapshot:
            print(f'{sport}: froze {snapshot(sport)}')
        update(sport)
        print(f'{sport}: wrote {GOLDEN / sport}/payload.json and page.html')
    return 0


if __name__ == '__main__':
    sys.exit(main())
