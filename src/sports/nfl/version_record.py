"""Each model version's record on its own live picks (Stage 119 item 65).

The Changelog page lists every release from config.VERSION_HISTORY: what
changed and why. This adds what each version then did: every graded pick
carries the `model_version` it was saved under, so the graded weeks can be
grouped by it. For each version: how many graded games, the weeks they span,
how often the board's lead model (Model B where it had a number, else Model
A, as the board shows) picked the winner, and its log loss beside the
market's on the games the market priced.

Versions ran on different weeks, so these are each version's own games, not
a like-for-like ranking of versions; the page says so. A game with no
winner (a tie) is not counted, as grading leaves it out of every record.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from typing import Any

Pick = Mapping[str, Any]
WeekKey = tuple[int, int]


def _log_loss(p: float, home_won: int) -> float:
    p = min(max(p, 1e-6), 1 - 1e-6)
    return -math.log(p if home_won else 1 - p)


def lead_prob(g: Pick) -> float | None:
    b = g.get('model_b_home_win_prob')
    if b is not None:
        return float(b)
    a = g.get('model_a_home_win_prob')
    return None if a is None else float(a)


def by_version(graded: Mapping[WeekKey, Iterable[Pick]]) -> dict[str, dict[str, Any]]:
    """{version: its record} over every graded week."""
    acc: dict[str, dict[str, Any]] = {}
    for (season, week), games in sorted(graded.items()):
        for g in games:
            won, version, p = g.get('actual_home_win'), g.get('model_version'), lead_prob(g)
            if won not in (0, 1) or version is None or p is None:
                continue
            r = acc.setdefault(str(version), {'games': 0, 'right': 0, 'll': 0.0, 'market_games': 0,
                                              'market_ll': 0.0, 'model_ll_priced': 0.0, 'weeks': []})
            r['games'] += 1
            r['right'] += int((p >= 0.5) == bool(won))
            r['ll'] += _log_loss(p, int(won))
            m = g.get('market_prob_home')
            if m is not None:
                r['market_games'] += 1
                r['market_ll'] += _log_loss(float(m), int(won))
                r['model_ll_priced'] += _log_loss(p, int(won))
            label = f'{season} week {week}'
            if label not in r['weeks']:
                r['weeks'].append(label)
    out: dict[str, dict[str, Any]] = {}
    for version, r in acc.items():
        n, m = r['games'], r['market_games']
        out[version] = {'games': n, 'right': r['right'], 'first_week': r['weeks'][0], 'last_week': r['weeks'][-1],
                        'log_loss': round(r['ll'] / n, 4),
                        'priced_games': m,
                        'log_loss_priced': round(r['model_ll_priced'] / m, 4) if m else None,
                        'market_log_loss': round(r['market_ll'] / m, 4) if m else None}
    return out


def with_records(history: Iterable[Mapping[str, Any]], records: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The version history as the page gets it: each entry as written, plus `measured` (None when no graded pick
    was saved under that version)."""
    return [{**v, 'measured': records.get(str(v['version']))} for v in history]
