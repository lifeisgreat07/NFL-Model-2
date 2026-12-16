"""What changed between a week's last preview and its lock (Stage 119 item 66).

A held week's picks are previewed on the board (weekly_update.save_preview)
and overwritten by each holding run; the run that locks the week deletes the
preview (Stage 30 item 3). Just before that, `record` compares the two and
keeps the comparison, so the locked week can say what moved since the
preview: which picks changed side, each game's chance then and now, and any
starting quarterback that changed. The preview itself is still deleted.

Written once per week into results/nfl/preview_changes_<season>.json, never
rewritten: like the picks, the record of a lock is permanent. A week that
locked with no preview (nothing held it) has no entry. Nothing here changes
a pick; it only describes two files that already exist.
"""
from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from src.sports.nfl.paths import RESULTS_DIR

Pick = Mapping[str, Any]


def lead(p: Pick) -> tuple[str, float | None]:
    """The model the board leads with and its home chance: Model B where it has a number, else Model A."""
    b = p.get('model_b_home_win_prob')
    if b is not None:
        return 'model_b', float(b)
    a = p.get('model_a_home_win_prob')
    return 'model_a', None if a is None else float(a)


def side(p: Pick, prob: float | None) -> str | None:
    """The picked team, as picks_csv.pick has it: home at 0.5 or above."""
    if prob is None:
        return None
    return str(p['home']) if prob >= 0.5 else str(p['away'])


def _key(p: Pick) -> tuple[str, str]:
    return str(p['away']), str(p['home'])


def _round(v: float | None) -> float | None:
    return None if v is None else round(v, 4)


def compare(preview: Iterable[Pick], locked: Iterable[Pick]) -> dict[str, Any]:
    """Game by game, the preview's lead chance and pick against the lock's, and any quarterback that changed."""
    before = {_key(p): p for p in preview}
    after = {_key(p): p for p in locked}
    games = []
    for key in sorted(set(before) & set(after), key=lambda k: (str(after[k].get('gameday')), str(after[k].get('gametime_et')), k)):
        b, a = before[key], after[key]
        b_model, b_prob = lead(b)
        a_model, a_prob = lead(a)
        row: dict[str, Any] = {'away': key[0], 'home': key[1],
                               'preview': {'model': b_model, 'home_prob': _round(b_prob), 'pick': side(b, b_prob)},
                               'lock': {'model': a_model, 'home_prob': _round(a_prob), 'pick': side(a, a_prob)}}
        row['changed_side'] = row['preview']['pick'] != row['lock']['pick']
        qbs = {s: [b.get(f'{s}_qb'), a.get(f'{s}_qb')] for s in ('home', 'away')
               if b.get(f'{s}_qb') != a.get(f'{s}_qb')}
        if qbs:
            row['qb'] = qbs
        games.append(row)
    return {'games': games,
            'only_in_preview': [f'{k[0]} at {k[1]}' for k in sorted(set(before) - set(after))],
            'only_in_lock': [f'{k[0]} at {k[1]}' for k in sorted(set(after) - set(before))]}


def path_for(season: int, results_dir: Path | None = None) -> Path:
    return (RESULTS_DIR if results_dir is None else results_dir) / f'preview_changes_{season}.json'


def read(season: int, results_dir: Path | None = None) -> dict[str, Any]:
    p = path_for(season, results_dir)
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}


def record(season: int, week: int, preview: Sequence[Pick], locked: Sequence[Pick], locked_utc: str,
           results_dir: Path | None = None, rebuilt: str | None = None) -> bool:
    """Add the week's comparison to the season's file; False (and nothing written) when the week is
    already there or there was no preview. `rebuilt` names where a past week's files were read from."""
    if not preview:
        return False
    data = read(season, results_dir)
    label = f'{season}_week{week}'
    if label in data:
        return False
    entry: dict[str, Any] = {'season': season, 'week': week,
                             'previewed_utc': preview[0].get('previewed_utc'), 'locked_utc': locked_utc,
                             **compare(preview, locked)}
    if rebuilt:
        entry['rebuilt_from'] = rebuilt
    data[label] = entry
    out = path_for(season, results_dir)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix('.tmp')
    tmp.write_text(json.dumps(dict(sorted(data.items(), key=lambda kv: (kv[1]['season'], kv[1]['week']))),
                              indent=1) + '\n', encoding='utf-8')
    tmp.replace(out)
    return True
