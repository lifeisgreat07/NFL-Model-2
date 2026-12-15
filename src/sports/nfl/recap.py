"""The NFL's weekly recap (Stage 122 item 71): written by an agent from the week's numbers, then checked
by code before anything is published.

Three steps, so no model ever holds a write token and no model's word is taken for a number:

1. `facts` (code) gathers the latest graded week into one file: each forecaster's record that week and
   for the season, Model B's most confident miss and its boldest correct call, and how it did where it
   disagreed with the market. Chances are already whole percents for the pick's own side.
2. An agent (.github/workflows/nfl-weekly-recap.yml, read-only) writes a short recap from that file alone.
3. `check` (code) refuses a recap with any number the facts do not hold, any betting language, a link or
   an @ mention, or more than MAX_CHARS; `publish` writes a checked recap to
   results/nfl/recaps/<season>_week<NN>.md, which the Season Accuracy page shows.

    python -m src.sports.nfl.recap facts --season 2026 --out facts.json
    python -m src.sports.nfl.recap check --facts facts.json --recap recap.md
    python -m src.sports.nfl.recap publish --facts facts.json --recap recap.md
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from src.sports.nfl.paths import RESULTS_DIR

MAX_CHARS = 1200
FORECASTERS = (('model_b', 'Model B'), ('model_a', 'Model A'), ('market', 'The market'))
#: Words a recap of forecasts never uses: it is not betting advice.
BANNED = re.compile(r'\b(bet|bets|betting|wager|wagers|parlay|lock of the week|guarantee[ds]?|sure thing|units?)\b', re.I)
LINKISH = re.compile(r'https?:|www\.|\]\(|<a\b|<img|@\w')
NUMBER = re.compile(r'\d+(?:\.\d+)?')


def graded_weeks(season: int, results_dir: Path | None = None) -> dict[int, list[dict[str, Any]]]:
    folder = RESULTS_DIR if results_dir is None else results_dir
    out = {}
    for f in folder.glob(f'{season}_week*_graded.json'):
        m = re.fullmatch(rf'{season}_week(\d+)_graded', f.stem)
        rows = json.loads(f.read_text(encoding='utf-8')) if m else []
        if m and rows:
            out[int(m.group(1))] = rows
    return out


def record(rows: Iterable[Mapping[str, Any]], key: str) -> dict[str, int]:
    marks = [r.get(f'{key}_correct') for r in rows]
    return {'right': sum(1 for m in marks if m == 1), 'wrong': sum(1 for m in marks if m == 0)}


def pick_chance(r: Mapping[str, Any]) -> tuple[str, int] | None:
    """Model B's side and its chance for that side in whole percent (Model A's where B has none)."""
    p = r.get('model_b_home_win_prob')
    p = r.get('model_a_home_win_prob') if p is None else p
    if p is None:
        return None
    side = r['home'] if p >= 0.5 else r['away']
    return side, round(100 * (p if p >= 0.5 else 1 - p))


def facts(season: int, results_dir: Path | None = None) -> dict[str, Any] | None:
    weeks = graded_weeks(season, results_dir)
    if not weeks:
        return None
    week = max(weeks)
    rows = weeks[week]
    season_rows = [r for w in sorted(weeks) for r in weeks[w]]
    picks = []
    for r in rows:
        pc = pick_chance(r)
        if pc is None or r.get('actual_home_win') not in (0, 1):
            continue
        side, chance = pc
        won = (r['actual_home_win'] == 1) == (side == r['home'])
        market = r.get('market_prob_home')
        market_side = None if market is None or market == 0.5 else (r['home'] if market > 0.5 else r['away'])
        picks.append({'game': f"{r['away']} at {r['home']}", 'pick': side, 'chance': chance, 'right': won,
                      'market_side': market_side})
    misses = [p for p in picks if not p['right']]
    against = [p for p in picks if p['market_side'] and p['market_side'] != p['pick']]
    bold = [p for p in against if p['right']]
    return {
        'season': season, 'week': week, 'games': len(rows),
        'this_week': {name: record(rows, key) for key, name in FORECASTERS},
        'season_to_date': {name: record(season_rows, key) for key, name in FORECASTERS},
        'most_confident_miss': max(misses, key=lambda p: p['chance']) if misses else None,
        'against_the_market': {'picks': len(against), 'right': len(bold)},
        'boldest_right_call': min(bold, key=lambda p: p['chance']) if bold else None,
    }


def allowed_numbers(f: Mapping[str, Any]) -> set[str]:
    """Every number the facts hold, as a recap may write it."""
    out: set[str] = set()

    def walk(v: Any) -> None:
        if isinstance(v, bool):
            return
        if isinstance(v, (int, float)):
            out.add(str(int(v)) if float(v).is_integer() else str(v))
        elif isinstance(v, Mapping):
            for x in v.values():
                walk(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x)
        elif isinstance(v, str):
            out.update(NUMBER.findall(v))
    walk(f)
    for rec in list(f['this_week'].values()) + list(f['season_to_date'].values()):
        n = rec['right'] + rec['wrong']
        out.add(str(n))
        if n:
            out.add(str(round(100 * rec['right'] / n)))
    return out


def check(text: str, f: Mapping[str, Any]) -> list[str]:
    problems = []
    if not text.strip():
        problems.append('the recap is empty')
    if len(text) > MAX_CHARS:
        problems.append(f'the recap runs to {len(text)} characters; the limit is {MAX_CHARS}')
    ok = allowed_numbers(f)
    bad = sorted({n for n in NUMBER.findall(text) if n not in ok}, key=lambda s: float(s))
    if bad:
        problems.append('numbers the week\'s facts do not hold: ' + ', '.join(bad))
    if BANNED.search(text):
        problems.append(f'betting language: "{BANNED.search(text).group(0)}"')  # type: ignore[union-attr]
    if LINKISH.search(text):
        problems.append('a link, an image or an @ mention')
    return problems


def publish(text: str, f: Mapping[str, Any], results_dir: Path | None = None) -> Path:
    folder = (RESULTS_DIR if results_dir is None else results_dir) / 'recaps'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{f['season']}_week{int(f['week']):02d}.md"
    path.write_text(text.strip() + '\n', encoding='utf-8')
    return path


def latest(results_dir: Path | None = None) -> dict[str, Any] | None:
    """The newest published recap, for the page: its season, week and paragraphs."""
    folder = (RESULTS_DIR if results_dir is None else results_dir) / 'recaps'
    files = sorted(folder.glob('*_week*.md')) if folder.is_dir() else []
    if not files:
        return None
    m = re.fullmatch(r'(\d{4})_week(\d+)', files[-1].stem)
    if not m:
        return None
    paras = [p.strip() for p in files[-1].read_text(encoding='utf-8').split('\n\n') if p.strip()]
    return {'season': int(m.group(1)), 'week': int(m.group(2)), 'paragraphs': paras}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('facts')
    a.add_argument('--season', type=int, required=True)
    a.add_argument('--out', type=Path, required=True)
    for name in ('check', 'publish'):
        s = sub.add_parser(name)
        s.add_argument('--facts', type=Path, required=True)
        s.add_argument('--recap', type=Path, required=True)
    args = ap.parse_args(argv)
    if args.cmd == 'facts':
        f = facts(args.season)
        if f is None:
            print(f'No graded week in {args.season} yet: nothing to recap.')
            return 1
        args.out.write_text(json.dumps(f, indent=1) + '\n', encoding='utf-8')
        print(f"Facts for {args.season} week {f['week']} written to {args.out}")
        return 0
    f = json.loads(args.facts.read_text(encoding='utf-8'))
    text = args.recap.read_text(encoding='utf-8') if args.recap.exists() else ''
    problems = check(text, f)
    if problems:
        print('The recap was not published:\n- ' + '\n- '.join(problems), file=sys.stderr)
        return 1
    if args.cmd == 'publish':
        print(f'Published {publish(text, f)}')
    else:
        print('The recap passes every check.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
