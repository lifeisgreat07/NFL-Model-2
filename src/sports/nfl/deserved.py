"""Who deserved to win (Stage 119 item 62): each finished game measured by how well each offence played,
not by the score.

A pick is graded on who won. A game can be won by the team that played worse: a fumble returned for a
touchdown, a missed kick, a last-play heave. The plainest public measure of how well each side actually
played is expected points added per play (nflverse's `epa`): for every play the offence ran, how much
it changed the points the offence could expect from that spot. Each team's offence EPA per play on its
runs and passes is set side by side; the team whose offence did better by at least `MARGIN` "deserved"
the game, and closer than that it is called even.

This describes games that are over. It never changes a pick, a grade or a record; the board shows it
beside a graded game's result as context, and it can disagree with the result on purpose.

    python -m src.sports.nfl.deserved --season 2026

writes results/nfl/deserved_<season>.json, every final game of the season, recomputed each run (nflverse
corrects play-by-play after the fact, so the file follows it).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd

from src.sports.nfl.paths import RESULTS_DIR, parse_week

#: Offence EPA per play closer than this is called even (about one good play's worth over a game).
MARGIN = 0.05
PLAY_TYPES = ('pass', 'run')


def by_game(plays: pd.DataFrame) -> list[dict[str, Any]]:
    """One row per finished game in `plays`: each side's offence EPA per play and plays run, who scored more,
    and who deserved it (None when even)."""
    p = plays[plays['play_type'].isin(PLAY_TYPES) & plays['epa'].notna() & plays['posteam'].notna()]
    out = []
    for (season, week, home, away), g in p.groupby(['season', 'week', 'home_team', 'away_team'], sort=True):
        off = g.groupby('posteam')['epa'].agg(['mean', 'count'])
        if home not in off.index or away not in off.index:
            continue
        h, a = float(off.loc[home, 'mean']), float(off.loc[away, 'mean'])
        # The running score's highest value is the final: the last play's row can carry none.
        whole = plays[(plays['season'] == season) & (plays['week'] == week) & (plays['home_team'] == home)
                      & (plays['away_team'] == away)]
        hs, as_ = whole['total_home_score'].max(), whole['total_away_score'].max()
        winner = None
        if pd.notna(hs) and pd.notna(as_) and hs != as_:
            winner = home if hs > as_ else away
        deserved = None if abs(h - a) < MARGIN else (home if h > a else away)
        out.append({'season': int(season), 'week': int(week), 'home': str(home), 'away': str(away),
                    'home_epa_play': round(h, 3), 'away_epa_play': round(a, 3),
                    'home_plays': int(off.loc[home, 'count']), 'away_plays': int(off.loc[away, 'count']),
                    'winner': winner, 'deserved': deserved})
    return out


def write(season: int, plays: pd.DataFrame, results_dir: Path | None = None) -> Path:
    rows = by_game(plays[plays['season'] == season])
    out: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        out.setdefault(f"{r['season']}_week{r['week']}", []).append(r)
    path = (RESULTS_DIR if results_dir is None else results_dir) / f'deserved_{season}.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(dict(sorted(out.items(), key=lambda kv: parse_week(kv[0]) or (0, 0))), indent=1) + '\n',
                   encoding='utf-8')
    tmp.replace(path)
    return path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--season', type=int, required=True)
    args = ap.parse_args(argv)
    from src.sports.nfl.data_loader import load_plays
    plays = load_plays([args.season])
    path = write(args.season, plays)
    print(f'Who deserved to win: {path}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
