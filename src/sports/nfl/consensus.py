"""A consensus point spread from several sportsbooks (Stage 114 item 12), and the outside check on the
model it makes possible (item 19's purpose, without Kalshi).

The NFL's lines come from nflverse, which carries one number per game. This reads The Odds API (its free
plan: 500 credits a month; one call for every NFL game's spread costs one credit) and keeps, for each game,
the MEDIAN of the books' home spreads and how many books there were, never a book's own number: the
service's terms allow showing derived figures and forbid passing on its data as a feed. Kalshi was the
first idea for the outside check; its data terms forbid storing or sharing its prices without written
permission, so the check is against this consensus instead.

Each run records the games not yet started: the first consensus seen (`first`, normally the lock's) and
the latest (`last`, the nearest to kickoff this run saw), in data/nfl/consensus/<season>.json, keyed by
nflverse's game id. Without the ODDS_API_KEY secret it says so and does nothing: a missing key costs no pick.

    python -m src.sports.nfl.consensus --season 2026
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.sports.nfl.paths import TEAM_NAMES

ROOT = Path(__file__).resolve().parents[3]
FOLDER = ROOT / 'data' / 'nfl' / 'consensus'
URL = 'https://api.the-odds-api.com/v4/sports/americanfootball_nfl/odds/'
#: The Odds API's team names, where they differ from the page's.
OUTSIDE_NAMES = {'LA': 'Los Angeles Rams', 'LAC': 'Los Angeles Chargers', 'NYG': 'New York Giants',
                 'NYJ': 'New York Jets'}
ABBR = {OUTSIDE_NAMES.get(k, v): k for k, v in TEAM_NAMES.items()}


def fetch(key: str, opener: Callable[[str], bytes] | None = None) -> list[dict[str, Any]]:
    q = urllib.parse.urlencode({'apiKey': key, 'regions': 'us', 'markets': 'spreads', 'oddsFormat': 'american'})

    def get(url: str) -> bytes:
        with urllib.request.urlopen(url, timeout=30) as r:
            return bytes(r.read())
    data = json.loads((opener or get)(f'{URL}?{q}'))
    return data if isinstance(data, list) else []


def home_spreads(event: Mapping[str, Any]) -> list[float]:
    """Each book's spread for the home side, in nflverse's sign (+ = home favoured)."""
    out = []
    for book in event.get('bookmakers') or []:
        for market in book.get('markets') or []:
            if market.get('key') != 'spreads':
                continue
            for o in market.get('outcomes') or []:
                if o.get('name') == event.get('home_team') and isinstance(o.get('point'), (int, float)):
                    out.append(-float(o['point']))
    return out


def consensus(events: Iterable[Mapping[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
    """(home, away) abbreviations -> the median home spread, how many books, and the kickoff."""
    out = {}
    for e in events:
        home, away = ABBR.get(str(e.get('home_team'))), ABBR.get(str(e.get('away_team')))
        spreads = home_spreads(e)
        if home and away and spreads:
            out[(home, away)] = {'spread': round(statistics.median(spreads), 1), 'books': len(spreads),
                                 'kickoff': e.get('commence_time')}
    return out


def game_ids(sched: Any) -> dict[tuple[str, str], str]:
    """Unplayed games of the schedule: (home, away) -> nflverse's game id."""
    out = {}
    for r in sched.itertuples():
        if getattr(r, 'home_score', None) is None or r.home_score != r.home_score:
            out[(str(r.home_team), str(r.away_team))] = str(r.game_id)
    return out


def record(saved: dict[str, Any], found: Mapping[tuple[str, str], Mapping[str, Any]],
           ids: Mapping[tuple[str, str], str], now: datetime) -> dict[str, Any]:
    """The season's record with this run's consensus: `first` kept, `last` replaced, games not started only."""
    stamp = now.strftime('%Y-%m-%dT%H:%M:%SZ')
    for pair, c in found.items():
        gid = ids.get(pair)
        if gid is None or (c.get('kickoff') and str(c['kickoff']) <= stamp):
            continue
        entry = {'spread': c['spread'], 'books': c['books'], 'at': stamp}
        saved.setdefault(gid, {'first': entry})['last'] = entry
    return saved


def read(season: int, folder: Path | None = None) -> dict[str, Any]:
    path = (FOLDER if folder is None else folder) / f'{season}.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}


def write(season: int, saved: Mapping[str, Any], folder: Path | None = None) -> Path:
    path = (FOLDER if folder is None else folder) / f'{season}.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(sorted(saved.items())), indent=1) + '\n', encoding='utf-8')
    return path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--season', type=int, required=True)
    args = ap.parse_args(argv)
    key = os.environ.get('ODDS_API_KEY', '').strip()
    if not key:
        print('No ODDS_API_KEY: the consensus line was not read (Stage 114 item 12).')
        return 0
    from src.sports.nfl.data_loader import load_schedule
    found = consensus(fetch(key))
    saved = record(read(args.season), found, game_ids(load_schedule(args.season)), datetime.now(UTC))
    write(args.season, saved)
    print(f'NFL consensus line: {len(found)} games priced by The Odds API; {len(saved)} games on record.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
