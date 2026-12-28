"""Closing line value for the NFL's picks (Stage 114, second part; items 1 and 2 for the NFL).

The NHL and NBA read each game's closing moneyline (src/core/closing.py). The NFL's market is the point
spread: each pick saves the spread it was made with (`spread_line`, + = home favoured, nflverse's
convention) and the market's chance from it (weekly_update.market_prob). nflverse keeps moving a game's
`spread_line` until kickoff and leaves the closing number there afterwards, so the schedule read after a
week is graded holds the close.

For each graded pick with both numbers: how far the spread moved toward the picked side, in points, and
the same move in the market's chance (src/core/closing.clv), and the log loss of the pick's lead model, the
market at the lock and the market at the close on the same games (src/core/closing.summary, so the page
reads it as it reads the NHL's and NBA's). Item 2 too: each forecast read as a spread (the model's chance
turned back into points on the same scale) against the final margin, so the model's error in points sits
beside the opening (lock) and closing spreads' errors. Written to results/nfl/clv_<season>.json by the weekly update
after grading; a forecaster's measure, never a bet, and it changes no pick or grade.

    python -m src.sports.nfl.closing_line --season 2026
"""
from __future__ import annotations

import argparse
import json
import math
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from src.core import closing
from src.sports.nfl.paths import RESULTS_DIR

#: weekly_update.market_prob: the market's home chance from a home spread.
SPREAD_SCALE = 5.5


def spread_prob(home_spread: float) -> float:
    return 1 / (1 + math.exp(-home_spread / SPREAD_SCALE))


def implied_spread(home_prob: float) -> float:
    """The home spread a chance stands for on the weekly run's scale: spread_prob's inverse."""
    p = min(max(home_prob, 1e-3), 1 - 1e-3)
    return SPREAD_SCALE * math.log(p / (1 - p))


def lead_model(p: Mapping[str, Any]) -> tuple[str, float | None]:
    b = p.get('model_b_home_win_prob')
    if b is not None:
        return 'model_b', float(b)
    a = p.get('model_a_home_win_prob')
    return 'model_a', None if a is None else float(a)


def nflverse_id(season: int, week: int, home: str, away: str) -> str:
    return f'{season}_{week:02d}_{away}_{home}'


def rows(graded: Iterable[Mapping[str, Any]], closes: Mapping[tuple[int, int, str, str], float],
         margins: Mapping[tuple[int, int, str, str], float] | None = None,
         consensus: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
    """Each graded pick with a lock spread and a closing spread, in src/core/closing's shape; with the
    final home margin and the model's spread when `margins` has the game."""
    out = []
    for g in graded:
        lock = g.get('spread_line')
        key = (int(g['season']), int(g['week']), str(g['home']), str(g['away']))
        close = closes.get(key)
        model, prob = lead_model(g)
        if lock is None or close is None or prob is None:
            continue
        pick = g['home'] if prob >= 0.5 else g['away']
        moved = (float(close) - float(lock)) * (1 if pick == g['home'] else -1)
        out.append({'game_id': '{}_{}_{}_{}'.format(*key), 'home': g['home'], 'away': g['away'], 'pick': pick,
                    'pick_model': model, model: prob, 'market': {'home_prob': round(spread_prob(float(lock)), 4)},
                    'close_prob': round(spread_prob(float(close)), 4), 'points_moved': round(moved, 1),
                    'home_win': g.get('actual_home_win')})
        if margins is not None and key in margins:
            out[-1].update(margin=float(margins[key]), model_spread=round(implied_spread(prob), 1),
                           lock_spread=float(lock), close_spread=float(close))
        seen = (consensus or {}).get(nflverse_id(*key))
        if seen and seen.get('first'):
            out[-1].update(consensus_spread=float(seen['first']['spread']), consensus_books=int(seen['first']['books']))
    return out


def consensus_check(rs: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Stage 114 items 12 and 19: the several-book consensus at the lock as the outside check. How often
    the pick's side was the consensus favourite, the model's record when it went against the consensus, and
    each forecast's miss in points on the games with a consensus and a final margin."""
    have = [r for r in rs if 'consensus_spread' in r]
    if not have:
        return None
    def favourite(r: Mapping[str, Any]) -> str | None:
        s = r['consensus_spread']
        return None if s == 0 else (r['home'] if s > 0 else r['away'])
    against = [r for r in have if favourite(r) not in (None, r['pick'])]
    won = [r for r in against if r['home_win'] in (0, 1) and (r['home_win'] == 1) == (r['pick'] == r['home'])]
    lost = [r for r in against if r['home_win'] in (0, 1) and (r['home_win'] == 1) != (r['pick'] == r['home'])]
    done = [r for r in have if 'margin' in r]
    miss = None if not done else {'n': len(done), **{k: round(sum(abs(r[f'{k}_spread'] - r['margin']) for r in done) / len(done), 2)
                                                     for k in ('model', 'lock', 'consensus')}}
    return {'n': len(have), 'with_consensus': len(have) - len(against), 'against_consensus': len(against),
            'against_won': len(won), 'against_lost': len(lost), 'miss': miss}


def spread_error(rs: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Mean absolute error in points of the model's spread, the lock spread and the closing spread against
    the final margin, on the same games (item 2). None before a game has a margin."""
    have = [r for r in rs if 'margin' in r]
    if not have:
        return None
    mae = {k: round(sum(abs(r[f'{k}_spread'] - r['margin']) for r in have) / len(have), 2)
           for k in ('model', 'lock', 'close')}
    return {'n': len(have), **mae}


def summary(rs: list[dict[str, Any]]) -> dict[str, Any]:
    closes = {r['game_id']: {'close_prob': r['close_prob']} for r in rs}
    outcomes = {r['game_id']: int(r['home_win']) for r in rs if r['home_win'] in (0, 1)}
    out = closing.summary(rs, closes, outcomes)
    moved = [r['points_moved'] for r in rs]
    out['mean_points_moved'] = round(sum(moved) / len(moved), 2) if moved else None
    out['spread_error'] = spread_error(rs)
    out['consensus'] = consensus_check(rs)
    return out


def closing_spreads(sched: Any) -> dict[tuple[int, int, str, str], float]:
    """nflverse's schedule: each played game's spread_line, which is its closing number once played."""
    out = {}
    for r in sched.itertuples():
        if getattr(r, 'home_score', None) is None or r.home_score != r.home_score or r.spread_line != r.spread_line:
            continue
        out[(int(r.season), int(r.week), str(r.home_team), str(r.away_team))] = float(r.spread_line)
    return out


def final_margins(sched: Any) -> dict[tuple[int, int, str, str], float]:
    """Each played game's final margin, home score minus away score (the spread's sign)."""
    out = {}
    for r in sched.itertuples():
        hs, as_ = getattr(r, 'home_score', None), getattr(r, 'away_score', None)
        if hs is None or as_ is None or hs != hs or as_ != as_:
            continue
        out[(int(r.season), int(r.week), str(r.home_team), str(r.away_team))] = float(hs) - float(as_)
    return out


def graded_picks(season: int, results_dir: Path | None = None) -> list[dict[str, Any]]:
    folder = RESULTS_DIR if results_dir is None else results_dir
    out: list[dict[str, Any]] = []
    for f in sorted(folder.glob(f'{season}_week*_graded.json')):
        if re.fullmatch(rf'{season}_week\d+_graded', f.stem):
            out += json.loads(f.read_text(encoding='utf-8'))
    return out


def write(season: int, graded: list[dict[str, Any]], closes: Mapping[tuple[int, int, str, str], float],
          results_dir: Path | None = None,
          margins: Mapping[tuple[int, int, str, str], float] | None = None,
          consensus: Mapping[str, Any] | None = None) -> dict[str, Any]:
    out = {'sport': 'nfl', 'season': season, **summary(rows(graded, closes, margins, consensus)),
           'note': ("Closing line value: how far the point spread moved toward the picked side between the lock "
                    "and kickoff, in points and in the market's chance. A forecaster's measure, not a bet.")}
    path = (RESULTS_DIR if results_dir is None else results_dir) / f'clv_{season}.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1) + '\n', encoding='utf-8')
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--season', type=int, required=True)
    args = ap.parse_args(argv)
    from src.sports.nfl.data_loader import load_schedule
    sched = load_schedule(args.season)
    from src.sports.nfl import consensus as outside
    out = write(args.season, graded_picks(args.season), closing_spreads(sched), margins=final_margins(sched),
                consensus=outside.read(args.season))
    print(f"NFL closing line value: {out['picks_with_close']} picks with a close, mean {out['mean_points_moved']} "
          f"points toward the picks")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
