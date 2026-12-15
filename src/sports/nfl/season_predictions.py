"""Pre-registered season predictions (Stage 124 item 69): every team's chance to make the playoffs and to
win its division, kept as it stood each week and graded only when the regular season is over.

The weekly run already simulates the rest of the season (data/nfl/playoff_odds.json) and overwrites it.
This keeps each week's numbers instead: `register` adds the current file to
data/nfl/season_predictions/<season>.json under its games-played count, once, never changed after, with
the time it was registered; the commit that adds it is the public proof that it came before the results.
`grade` waits for a simulation with no game left to play (every chance is then 0 or 100, which is the
outcome) and scores each registration with the Brier score, against a forecaster that gives every team
the same chance (14 of 32 make the playoffs; one in four wins its division). Lower is better.

    python -m src.sports.nfl.season_predictions --season 2026
"""
from __future__ import annotations

import argparse
import json
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / 'data' / 'nfl'
#: The flat forecaster the registrations are judged against: 14 of 32 teams make the playoffs, and each
#: of 8 divisions has 4 teams.
FLAT = {'playoff': 14 / 32, 'division': 1 / 4}


def register(saved: dict[str, Any], odds: Mapping[str, Any], now: datetime) -> bool:
    """Add this simulation under its games-played count; False when that count is already registered or
    the season is already over (a forecast made with nothing left to play forecasts nothing)."""
    key = str(int(odds['games_played']))
    if key in saved.get('registrations', {}) or int(odds['games_remaining']) == 0:
        return False
    teams = {t['team']: [round(float(t['playoff_pct']), 1), round(float(t['division_win_pct']), 1)] for t in odds['teams']}
    saved.setdefault('season', int(odds['season']))
    saved.setdefault('registrations', {})[key] = {
        'registered_at': now.strftime('%Y-%m-%dT%H:%M:%SZ'), 'games_remaining': int(odds['games_remaining']),
        'teams': teams}
    return True


def outcome(odds: Mapping[str, Any]) -> dict[str, list[int]] | None:
    """Each team's playoff and division result, from a simulation with nothing left to play; None before."""
    if int(odds['games_remaining']) != 0:
        return None
    return {t['team']: [int(round(float(t['playoff_pct']) / 100)), int(round(float(t['division_win_pct']) / 100))]
            for t in odds['teams']}


def brier(chances: Mapping[str, list[float]], result: Mapping[str, list[int]], which: int) -> float:
    teams = [t for t in result if t in chances]
    return round(sum((chances[t][which] / 100 - result[t][which]) ** 2 for t in teams) / len(teams), 4)


def grade(saved: dict[str, Any], result: Mapping[str, list[int]]) -> dict[str, Any]:
    """Each registration's Brier score for the playoffs and the divisions, beside the flat forecaster's."""
    flat = {t: [100 * FLAT['playoff'], 100 * FLAT['division']] for t in result}
    saved['graded'] = {
        'flat': {'playoff': brier(flat, result, 0), 'division': brier(flat, result, 1)},
        'by_registration': {k: {'playoff': brier(r['teams'], result, 0), 'division': brier(r['teams'], result, 1)}
                            for k, r in saved.get('registrations', {}).items()},
    }
    return saved


def path_for(season: int, data_dir: Path | None = None) -> Path:
    return (DATA if data_dir is None else data_dir) / 'season_predictions' / f'{season}.json'


def run(season: int, now: datetime, data_dir: Path | None = None) -> str:
    folder = DATA if data_dir is None else data_dir
    odds = json.loads((folder / 'playoff_odds.json').read_text(encoding='utf-8'))
    if int(odds['season']) != season:
        return f'playoff_odds.json is for {odds["season"]}, not {season}: nothing registered.'
    path = path_for(season, folder)
    saved = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    result = outcome(odds)
    if result is not None:
        grade(saved, result)
        said = 'the regular season is over: every registration graded.'
    elif register(saved, odds, now):
        said = f"registered the playoff and division chances after {odds['games_played']} games."
    else:
        return f"already registered after {odds['games_played']} games: nothing changed."
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(saved, indent=1) + '\n', encoding='utf-8')
    return said


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--season', type=int, required=True)
    args = ap.parse_args(argv)
    print('Season predictions: ' + run(args.season, datetime.now(UTC)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
