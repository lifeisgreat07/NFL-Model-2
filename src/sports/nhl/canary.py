"""The NHL's nightly canary: run the daily run's reads every night and keep none.

The NFL's canary exists because an upstream change crashed a locking run
with no warning (PR #6). The NHL's runs lock every day, so a source that
breaks matters the same day. Each step below is one read the daily run
makes, judged on the shape the run needs; a step that raises is recorded
and the rest still run, so one report names everything wrong tonight.

1. this season's schedule, through `schedule.load_schedule` (its own checks);
2. yesterday's and today's slates, through the lock rule;
3. a final game's box score, through `history.box_row` (the newest few finals are
   read; one the league has not settled yet is waited for up to `UNSETTLED_HOURS`,
   then it fails the night);
4. the league's odds feed, through `market.parse` (no game priced at all, with
   one due to start, fails);
5. Daily Faceoff's page for today, through `goalies.parse_faceoff`;
6. a club's roster, through `roster.goalies_of`.

Exit 1 on any error. The workflow that schedules this, and turns a failure
into an issue titled "NHL: ...", waits for Stage 52, which moves the alert
code into the core.

    python -m src.sports.nhl.canary [--report nhl-canary-report.md]
"""
from __future__ import annotations

import argparse
import json
import traceback
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from src.core.sport import GameStatus
from src.sports.nhl import goalies, history, injuries, market, roster
from src.sports.nhl import schedule as nhl_schedule
from src.sports.nhl.lock import GameLock

Step = Callable[[dict[str, Any]], str]

#: A final game whose box score still lacks its starter flags this long after
#: it started is not going to settle by itself: a game ends about two and a
#: half hours in and the league sets the flags minutes later (seen 2026-10-05,
#: and again on game 2026020118 at the 2026-10-16 canary, issue 495). The
#: daily import retries such a game silently, so past this it would retry for
#: ever and nothing would say so. Under it the canary does not fail.
UNSETTLED_HOURS = 12
#: How many of the newest finals one night looks through for a settled one.
LOOKBACK = 5
#: With a game due to start this soon, an odds feed that prices nothing at all fails the night.
MARKET_AHEAD_HOURS = 36


def step_schedule(state: dict[str, Any]) -> str:
    season = nhl_schedule.current_season(state['now'])
    state['schedule'] = nhl_schedule.load_schedule(season, get=lambda u: json.loads(state['get'](u)))
    return f'{len(state["schedule"])} games in {season}'


def step_lock(state: dict[str, Any]) -> str:
    sched = state['schedule']
    today = pd.Timestamp(state['now']).tz_convert('America/New_York').strftime('%Y-%m-%d')
    d = GameLock().decide(sched[sched['slate'] == today], state['now'])
    return f'today: lock {len(d.lock)}, hold {len(d.hold)}, started {len(d.started)}'


def step_box_score(state: dict[str, Any]) -> str:
    finals = state['schedule'][state['schedule']['status'] == GameStatus.FINAL.value]
    if finals.empty:
        return 'no final game yet this season (not an error)'
    finals = finals.assign(_start=pd.to_datetime(finals['start_utc'], utc=True)).sort_values('_start', ascending=False)
    waiting: list[str] = []
    settled: list[str] = []
    for _, g in finals.head(LOOKBACK).iterrows():
        hours = (state['now'] - g['_start'].to_pydatetime()).total_seconds() / 3600
        try:
            row = history.box_row(json.loads(state['get'](history.BOX.format(gid=g['game_id']))), str(g['game_type']))
        except history.HistoryError as exc:
            if hours >= UNSETTLED_HOURS:
                raise history.HistoryError(f'{exc}; the game started {hours:.0f} hours ago and is not settling, '
                                           f'so the daily import cannot store it') from exc
            waiting.append(str(g['game_id']))
            continue
        settled.append(f'game {row["game_id"]}: shots {row["home_sog"]}-{row["away_sog"]}, both starters flagged')
    if not settled:
        return (f'no settled box score yet: {", ".join(waiting)} final but not settled (under {UNSETTLED_HOURS} '
                f'hours since the start; the daily run retries it; not an error)')
    note = settled[0]
    if waiting:
        note += (f'; {", ".join(waiting)} final but not settled yet (under {UNSETTLED_HOURS} hours since the '
                 f'start; the daily run retries it)')
    return note


def step_market(state: dict[str, Any]) -> str:
    """The odds feed, through `market.parse`. A feed that answers with no
    games, or under a renamed key, parses to nothing at all and used to pass
    as "0 games priced" (audit 7, R4); with a game due to start within
    `MARKET_AHEAD_HOURS` it now fails the night. The feed's games need not be
    the coming slate's (the 2026-11-03 06:40 UTC canary: 4 games priced, a
    slate of 11 held), so the test is "none priced at all", not "none of
    today's slate priced"."""
    rows, missing = market.parse(json.loads(state['get'](market.SOURCE)), state['now'])
    if missing:
        raise ValueError('; '.join(missing))
    sched = state.get('schedule')
    if not rows and sched is not None:
        now = pd.Timestamp(state['now']).tz_convert('UTC')
        due = sched[(sched['status'] == GameStatus.SCHEDULED.value)
                    & (pd.to_datetime(sched['start_utc'], utc=True) > now)
                    & (pd.to_datetime(sched['start_utc'], utc=True) <= now + pd.Timedelta(hours=MARKET_AHEAD_HOURS))]
        if len(due):
            raise ValueError(f'the odds feed priced no game, with {len(due)} due to start within '
                             f'{MARKET_AHEAD_HOURS} hours (an empty or renamed payload parses to nothing)')
    return f'{len(rows)} games priced'


def step_goalies(state: dict[str, Any]) -> str:
    """Daily Faceoff's page for today, read as the daily run reads it: a fetch that fails is tried
    again after 60 and 60 seconds (`daily.read_goalie_page`). Stage 113: the page answers GitHub's
    runners with a 403 now and then, and a single read failed the canary on 2026-12-02 and 12-04
    (#870, #874): a block, not a change of shape, which is what the canary is for. A block that
    outlasts the re-reads still fails the night, as does a page `parse_faceoff` refuses."""
    # The daily run's reader, imported here: daily is the heavier module, and only this step needs it.
    from src.sports.nhl import daily

    day = pd.Timestamp(state['now']).tz_convert('America/New_York').strftime('%Y-%m-%d')
    page = daily.read_goalie_page(state['get'], day, sleep=state.get('sleep'))
    rows = goalies.parse_faceoff(page.decode('utf-8', 'replace'), state['now'])
    attached = goalies.attach_games(rows, state['schedule'][state['schedule']['slate'] == day].to_dict('records'))
    return f'{len(attached)} games with projected goalies'


def step_roster(state: dict[str, Any]) -> str:
    gs = roster.goalies_of(json.loads(state['get'](roster.ROSTER.format(club='TOR'))))
    if not gs:
        raise ValueError('a roster with no goalies')
    return f'{len(gs)} goalies on a roster'


def step_injuries(state: dict[str, Any]) -> str:
    """Stage 116 item 18: the injury list is the one feed the daily run reads that this did not. Its shape is
    `injuries.latest`'s to check (a parquet file, its columns, rows, clubs it can name). A club it cannot name fails
    the step here, where the daily run only says DEGRADED and leaves that club's players out: a renamed club is the
    drift this is for."""
    got = injuries.latest(state['get'](injuries.source(nhl_schedule.current_season(state['now']))))
    if got.unknown:
        raise ValueError(f'clubs the injury list names that no club matches: {got.unknown}')
    return f'{len(got.table)} players listed on {got.day}'


STEPS: list[tuple[str, Step]] = [
    ('schedule', step_schedule), ('lock', step_lock), ('box score', step_box_score),
    ('market', step_market), ('goalies', step_goalies), ('roster', step_roster), ('injuries', step_injuries),
]


def run(now: datetime, get: Callable[[str], bytes] = history.fetch,
        steps: list[tuple[str, Step]] | None = None,
        sleep: Callable[[float], None] | None = None) -> tuple[list[str], list[str]]:
    """(errors, notes) for one night. `sleep` is the goalie step's wait between reads (tests pass one)."""
    state: dict[str, Any] = {'now': now, 'get': get, 'sleep': sleep}
    errors, notes = [], []
    for name, step in steps or STEPS:
        try:
            notes.append(f'{name}: {step(state)}')
        except Exception as exc:  # the crash is the finding
            errors.append(f'{name} raised {type(exc).__name__}: {exc}')
            notes.append(f'{name}: FAILED\n\n```\n{traceback.format_exc(limit=3)}```')
    return errors, notes


def main(argv: list[str] | None = None, now: datetime | None = None,
         get: Callable[[str], bytes] = history.fetch) -> int:
    ap = argparse.ArgumentParser(description='The NHL nightly canary')
    ap.add_argument('--report', default=None)
    args = ap.parse_args(argv)
    errors, notes = run(now or datetime.now(UTC), get)
    text = '# NHL nightly canary\n\n' + '\n'.join(f'- {n}' for n in notes) + '\n'
    if errors:
        text += '\n## Errors\n\n' + '\n'.join(f'- {e}' for e in errors) + '\n'
    print(text)
    if args.report:
        Path(args.report).write_text(text, encoding='utf-8')
    return 1 if errors else 0


if __name__ == '__main__':
    raise SystemExit(main())
