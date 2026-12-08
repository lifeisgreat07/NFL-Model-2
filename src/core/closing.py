"""Closing prices and closing line value for the day sports' saved picks (Stage 114).

A pick records the market's price at the run that saved it (the lock price). How good a forecaster
is shows in where the market went next: if the price moved toward the side the model picked between
the lock and the start, the model saw something the market then agreed with. That move, measured
in the market's own (margin-free) home probability, is the pick's **closing line value**:

    clv = close_prob - lock_prob   for a home pick
    clv = lock_prob - close_prob   for an away pick

so a positive number always means the market moved toward the model. It is a forecaster's
measure, never a bet: nothing here prices a wager.

ESPN keeps each game's opening and closing moneyline after the game (read for an NBA game on
2026-12-07: DraftKings opened the home side at +121 and closed at +124). So no run has to be
awake at puck drop: after a game is final, `collect` reads its close once and adds it to
`data/<sport>/closing/<season>.json`, a few games a run (`READS_PER_RUN`), oldest first, which
also fills in the season's earlier picks over a few runs. A row is written once and never
rewritten; a game ESPN gives no close for is tried again by later runs.

`summary` turns the picks and their closes into `results/<sport>/clv_<season>.json`: how many
picks have a close, the mean closing line value in probability points, how often the market moved
toward the model, against it, or not at all, and the log loss of the model, the lock price and the
closing price on the same games (the market's close is the strongest forecast there is, so a model
whose log loss is near it is doing well).
"""
from __future__ import annotations

import json
import math
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

Json = Any

#: Closes read per run at most: a run reads one odds file per game, and the season's earlier
#: picks are filled in over a few runs rather than all at once.
READS_PER_RUN = 40
#: ESPN providers that publish a projection, not a price, and the live market's suffix.
PROJECTIONS = frozenset({'numberfire', 'teamrankings'})


def _num(value: Any) -> float | None:
    try:
        return float(str(value).replace('+', ''))
    except (TypeError, ValueError):
        return None


def _moneyline(block: Any) -> float | None:
    """An open or close block's moneyline: ESPN writes {'american': '+124', 'value': ..., ...}; a bare
    number or string is read as it is."""
    value = (block or {}).get('moneyLine') if isinstance(block, dict) else None
    if isinstance(value, dict):
        value = value.get('american') or value.get('alternateDisplayValue')
    return _num(value)


def implied(price: float) -> float:
    """The probability an American price implies, the margin still in it."""
    if price == 0 or -100 < price < 100:
        raise ValueError(f'not an American price: {price}')
    return -price / (-price + 100) if price < 0 else 100 / (price + 100)


def two_way(home_price: float, away_price: float) -> float:
    """The home side's probability with the margin taken out evenly."""
    h, a = implied(home_price), implied(away_price)
    return h / (h + a)


def _key(name: str) -> str:
    return ''.join(ch for ch in name.lower() if ch.isalnum())


def espn_close(odds: Json, provider: str | None = None) -> dict[str, Any] | None:
    """The opening and closing moneyline from ESPN's odds for one game: the pick's own book when
    ESPN lists it (names compared without spaces or case: 'Draft Kings' is 'DraftKings'), else the
    first provider that is neither live nor a projection site. None when neither has a usable close."""
    items = [it for it in (odds or {}).get('items') or []
             if 'live' not in str((it.get('provider') or {}).get('name') or '').lower()
             and _key(str((it.get('provider') or {}).get('name') or '')) not in PROJECTIONS]
    if provider:
        items.sort(key=lambda it: _key(str((it.get('provider') or {}).get('name') or '')) != _key(provider))
    for it in items:
        home, away = it.get('homeTeamOdds') or {}, it.get('awayTeamOdds') or {}
        hc, ac = (_moneyline(side.get('close')) for side in (home, away))
        if hc is None or ac is None or abs(hc) < 100 or abs(ac) < 100:
            continue
        out: dict[str, Any] = {'provider': str((it.get('provider') or {}).get('name') or ''),
                               'close_home': hc, 'close_away': ac, 'close_prob': round(two_way(hc, ac), 4)}
        ho, ao = (_moneyline(side.get('open')) for side in (home, away))
        if ho is not None and ao is not None and abs(ho) >= 100 and abs(ao) >= 100:
            out |= {'open_home': ho, 'open_away': ao, 'open_prob': round(two_way(ho, ao), 4)}
        return out
    return None


def read_closes(path: Path) -> dict[str, dict[str, Any]]:
    rows = json.loads(path.read_text(encoding='utf-8')) if path.exists() else []
    return {str(r['game_id']): r for r in rows}


def collect(picks: Iterable[Mapping[str, Any]], finals: set[str], path: Path,
            read: Callable[[Any], dict[str, Any] | None], limit: int = READS_PER_RUN) -> tuple[int, int]:
    """Read the close of each final game with a priced pick and no close yet, oldest first, at most
    `limit`; add each one found to `path`. `read(pick)` returns `espn_close`'s row or None, and may
    raise OSError or ValueError for a game it cannot read: that game is tried again next run.
    Returns (added, tried)."""
    have = read_closes(path)
    todo = sorted((p for p in picks if str(p['game_id']) in finals and p.get('market')
                   and str(p['game_id']) not in have), key=lambda p: (str(p.get('start_utc')), str(p['game_id'])))
    added, tried, rows = 0, 0, list(have.values())
    for p in todo[:limit]:
        tried += 1
        try:
            close = read(p)
        except (OSError, ValueError) as exc:
            print(f'closing price for {p["game_id"]}: not read: {exc}')
            continue
        if close is None:
            continue
        rows.append({'game_id': str(p['game_id']), 'start_utc': p.get('start_utc'), **close})
        added += 1
    if added:
        path.parent.mkdir(parents=True, exist_ok=True)
        rows.sort(key=lambda r: (str(r.get('start_utc')), r['game_id']))
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(rows, indent=1) + '\n', encoding='utf-8')
        tmp.replace(path)
    return added, tried


def clv(pick_home: bool, lock_prob: float, close_prob: float) -> float:
    """The market's move toward the picked side, in probability points (positive: toward the model)."""
    return (close_prob - lock_prob) if pick_home else (lock_prob - close_prob)


def _log_loss(p: float, home_win: int) -> float:
    p = min(max(p, 1e-6), 1 - 1e-6)
    return -math.log(p if home_win else 1 - p)


def summary(picks: Iterable[Mapping[str, Any]], closes: Mapping[str, Mapping[str, Any]],
            outcomes: Mapping[str, int]) -> dict[str, Any]:
    """Closing line value over every priced pick with a close, and the three log losses over those
    of them whose game has a result (`outcomes`: game id -> 1 if the home side won)."""
    moves, toward, against, level = [], 0, 0, 0
    model_ll, lock_ll, close_ll = [], [], []
    for p in picks:
        gid, m = str(p['game_id']), p.get('market') or {}
        c = closes.get(gid)
        if not c or m.get('home_prob') is None:
            continue
        lock, close = float(m['home_prob']), float(c['close_prob'])
        move = clv(p['pick'] == p['home'], lock, close)
        moves.append(move)
        toward, against, level = toward + (move > 1e-9), against + (move < -1e-9), level + (abs(move) <= 1e-9)
        if gid in outcomes:
            prob = p.get(p.get('pick_model') or 'model_a')
            if prob is not None:
                model_ll.append(_log_loss(float(prob), outcomes[gid]))
                lock_ll.append(_log_loss(lock, outcomes[gid]))
                close_ll.append(_log_loss(close, outcomes[gid]))
    n = len(moves)

    def mean(xs: list[float]) -> float | None:
        return round(sum(xs) / len(xs), 4) if xs else None

    return {'picks_with_close': n, 'mean_clv_points': None if not n else round(100 * sum(moves) / n, 2),
            'toward_model': toward, 'against_model': against, 'no_move': level,
            'graded_with_close': len(model_ll), 'log_loss': {'model': mean(model_ll), 'lock_price': mean(lock_ll),
                                                              'closing_price': mean(close_ll)}}


def write_summary(path: Path, sport: str, season: int, picks: Iterable[Mapping[str, Any]],
                  closes: Mapping[str, Mapping[str, Any]], outcomes: Mapping[str, int]) -> dict[str, Any]:
    out = {'sport': sport, 'season': season, **summary(picks, closes, outcomes),
           'note': ('Closing line value: the market\'s move between the pick\'s lock price and the closing price '
                    'toward the picked side, in probability points. A forecaster\'s measure, not a bet.')}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1) + '\n', encoding='utf-8')
    return out
