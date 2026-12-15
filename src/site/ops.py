"""The Operations page (Stage 116 items 25, 16 and 28; Mark chose option A, "status board", of the rendered
"Operations page layout options" on 2026-12-13): how the site's unattended machinery is doing, in public.

Three parts, top to bottom:

- **Freshness** (item 16): a tile per sport saying how current its data is. The build hands over dates only: when the
  newest pick was saved, the day its schedule and ratings are as of, how far the grading reaches, and its last and
  next games. The tile's colour is worked out in the visitor's browser against the visitor's clock (ops.js), as the
  home page works out its cards: a page built at 14:00 and not rebuilt since must not go on saying "fresh".
- **Runs**: each unattended job's last 14 runs, from `data/recent_runs.json`, which the deploy reads from GitHub's
  Actions API before it builds (src/sports/nfl/recent_runs.py, `by_workflow`).
- **Incidents** (item 28): every alert of the last 90 days, open and closed, from `data/incidents.json`, read the same
  way (src/core/incidents.py).

Either file missing (a local build, or a read that failed) and its section says it was not read for this build; the
page is still built. The page is built in a process of its own by src/site/build.py, like the home page, so its
failure costs only this page.

    python -m src.site.ops --out _site/ops/index.html
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.core import page_render
from src.core.page_fill import font_faces_css, safe_json

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = Path(__file__).resolve().parent / 'ops'
SHARED_STYLES = ROOT / 'src' / 'dashboard' / 'styles.css'
DAY_SPORTS = ('nhl', 'nba')


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else None


def _season(folder: Path, pattern: str) -> int | None:
    seasons = [int(m.group(1)) for p in folder.glob('*') if (m := re.fullmatch(pattern, p.name))]
    return max(seasons) if seasons else None


def day_sport(sport: str, root: Path, now: datetime) -> dict[str, Any]:
    """A day sport's dates: the newest saved pick, the schedule's day, the grading's reach, the last and next games."""
    results = root / 'results' / sport
    season = _season(results, r'schedule_(\d{4})\.json')
    if season is None:
        return {'built': False}
    schedule = _read(results / f'schedule_{season}.json') or {}
    forward = _read(results / f'forward_{season}.json') or {}
    saved = []
    for p in (root / 'predictions' / sport / str(season)).glob('*.json'):
        stamp = (_read(p) or {}).get('saved_utc')
        if stamp:
            saved.append(stamp)
    stamp = now.strftime('%Y-%m-%dT%H:%M:%SZ')
    starts = sorted(g['start_utc'] for g in schedule.get('games', []) if g.get('start_utc'))
    return {'built': True, 'season': season, 'saved_utc': max(saved) if saved else None,
            'as_of': schedule.get('as_of'), 'graded_through': forward.get('through'),
            'last_game_utc': max((s for s in starts if s <= stamp), default=None),
            'next_game_utc': min((s for s in starts if s > stamp), default=None)}


def nfl(root: Path) -> dict[str, Any]:
    """The NFL's dates: the newest locked week and its first and last kickoffs, and the newest graded week."""
    from src.site.home import nfl_kickoff
    weeks = {}
    for p in (root / 'predictions' / 'nfl').glob('*_week*.json'):
        m = re.fullmatch(r'(\d{4})_week(\d+)', p.stem)
        if m:
            weeks[(int(m.group(1)), int(m.group(2)))] = p
    if not weeks:
        return {'built': False}
    season, week = max(weeks)
    kicks = sorted(k for g in (_read(weeks[(season, week)]) or []) if (k := nfl_kickoff(g)))
    graded = [int(m.group(1)) for p in (root / 'results' / 'nfl').glob(f'{season}_week*_graded.json')
              if (m := re.search(r'_week(\d+)_graded', p.name))]
    return {'built': True, 'season': season, 'locked_week': week,
            'first_kickoff_utc': kicks[0] if kicks else None, 'last_kickoff_utc': kicks[-1] if kicks else None,
            'graded_week': max(graded) if graded else None}


def facts(root: Path = ROOT, now: datetime | None = None, runs: Path | None = None,
          incidents: Path | None = None) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    recent = _read(runs or root / 'data' / 'recent_runs.json')
    alerts = _read(incidents or root / 'data' / 'incidents.json')
    return {'built_utc': now.strftime('%Y-%m-%dT%H:%M:%SZ'),
            'fresh': {'nfl': nfl(root), **{s: day_sport(s, root, now) for s in DAY_SPORTS}},
            'runs': None if recent is None or 'by_workflow' not in recent
            else {'read_utc': recent.get('read_utc'), 'by_workflow': recent['by_workflow']},
            'incidents': alerts}


def render(data: dict[str, Any], font_faces: str = '') -> str:
    """The page, by the renderer every page shares (src/core/page_render.py)."""
    return page_render.finish(page_render.assemble(TEMPLATE, {'styles.css': SHARED_STYLES}),
                              {'__FONT_FACES__': font_faces, '__OPS_JSON__': safe_json(data)})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build the site's Operations page")
    ap.add_argument('--out', default='_site/ops/index.html')
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(facts(), font_faces_css()), encoding='utf-8')
    print(f'wrote {out} ({out.stat().st_size} bytes)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
