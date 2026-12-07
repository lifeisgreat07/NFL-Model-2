"""A safety net for the Weekly update's slots (Stage 109).

The Thursday 11:00 UTC run locks the week before Thursday night's kickoff
(src/sports/nfl/weekly_update.py, SCHEDULED_RUNS_UTC). cron-job.org starts it
on time; GitHub's own cron sends a copy hours late, on 2026-12-03 twenty hours
late, after the Thursday game. So a run that FAILS, or a dispatch that never
comes, left that night's game unpicked unless someone dispatched the workflow
by hand the same day (context.md, "A failed Thursday run ...").

This module decides, for the current slot, whether the Weekly update should
be started once more, and starts it:

  served    -- the slot is marked served on origin/main
               (data/nfl/run_slots/weekly-update.json, src/sports/nfl/slot_guard.py).
               Nothing to do.
  running   -- a Weekly update run of this slot is queued or in progress. Its
               completion starts this net again (workflow_run).
  waiting   -- no run of this slot has started and the slot is under GRACE
               old: cron-job.org may still be on its way.
  retried   -- the net already started one run for this slot and the slot is
               still open. Never a second: an alert says so, and the run by
               hand is Mark's.
  dispatch  -- the slot is open and no run is going: a run failed before it
               marked the slot (its lock step failed), or none started. One
               `workflow_dispatch` of the Weekly update, on main.

A run that locked the week and failed later (grading, say) has marked its slot
(nfl-weekly-update.yml, "Mark the slot served"), so it is `served`: the week's
picks are saved, and grading retries at the next slot. A run started after a
kickoff still locks every game not yet started (weekly_update.py), so the net
starts it whatever the hour; it is fast enough to matter because it fires the
moment the failed run completes (workflow_run) and, for a run that never
started, at cron-job.org's 11:45 UTC dispatch of this net.

The net's own run is told apart by who started it: a dispatch made with the
workflow's token is triggered by `github-actions[bot]`; cron-job.org's and
Mark's are triggered by the account.

Run with:
    python3 -m src.sports.nfl.lock_net decide   # print the verdict, start the run if `dispatch`
    python3 -m src.sports.nfl.lock_net decide --dry-run
Stdlib only, so its workflow installs nothing.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from src.sports.nfl.slot_guard import WORKFLOW_SLOTS, current_slot, slot_key

WORKFLOW_FILE = 'nfl-weekly-update.yml'
#: The page builder; started after the net's run succeeds, because a run
#: started with the workflow token may start no workflow_run of its own.
DEPLOY_FILE = 'deploy-pages.yml'
#: Who a dispatch made with the workflow token is triggered by.
NET_ACTOR = 'github-actions[bot]'
#: How long after its slot a run that never started is still awaited.
GRACE = timedelta(minutes=30)
#: How long to wait for the started run before giving up watching it.
WATCH = timedelta(minutes=40)
ACTIVE = frozenset({'queued', 'in_progress', 'waiting', 'requested', 'pending'})
TITLE = 'NFL: the lock safety net could not save the slot'


@dataclass(frozen=True)
class Run:
    id: int
    status: str
    conclusion: str | None
    actor: str
    created: datetime


def decide(slot: datetime, served: str | None, runs: Sequence[Run], now: datetime) -> tuple[str, str]:
    """(verdict, why) for `slot`, given the last served slot on origin/main
    and the Weekly update's runs created at or after the slot."""
    key = slot_key(slot)
    if served == key:
        return 'served', f'slot {key} is served on main'
    mine = [r for r in runs if r.created >= slot]
    going = [r for r in mine if r.status in ACTIVE]
    if going:
        return 'running', f'slot {key}: run {going[0].id} is {going[0].status}; the net looks again when it ends'
    if any(r.actor == NET_ACTOR for r in mine):
        return 'retried', (f'slot {key} is still open after the net\'s one re-run; '
                           f'dispatch the Weekly update by hand')
    if not mine and now - slot < GRACE:
        return 'waiting', f'slot {key}: no run yet, {int((now - slot).total_seconds() // 60)} minutes after it'
    if mine:
        last = max(mine, key=lambda r: r.created)
        return 'dispatch', f'slot {key} is open: run {last.id} ended {last.conclusion}'
    return 'dispatch', f'slot {key} is open: no run of it started'


Gh = Callable[[list[str]], str]


def _gh(args: list[str]) -> str:
    r = subprocess.run(['gh', *args], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip())
    return r.stdout


def _when(s: str) -> datetime:
    return datetime.fromisoformat(s.replace('Z', '+00:00'))


def list_runs(repo: str, since: datetime, gh: Gh = _gh) -> list[Run]:
    stamp = since.strftime('%Y-%m-%dT%H:%M:%SZ')
    data = json.loads(gh(['api', f'repos/{repo}/actions/workflows/{WORKFLOW_FILE}/runs'
                                 f'?per_page=30&created=%3E%3D{stamp}']))
    return [Run(int(x['id']), str(x['status']), x.get('conclusion'),
                str((x.get('triggering_actor') or x.get('actor') or {}).get('login', '')),
                _when(x['created_at'])) for x in data['workflow_runs']]


def served_on_main(repo: str, gh: Gh = _gh) -> str | None:
    """The served slot from origin/main, read through the API (no checkout needed)."""
    try:
        text = gh(['api', '-H', 'Accept: application/vnd.github.raw',
                   f'repos/{repo}/contents/data/nfl/run_slots/weekly-update.json?ref=main'])
    except RuntimeError:
        return None
    return str(json.loads(text)['slot'])


def dispatch(repo: str, file: str, gh: Gh = _gh) -> None:
    gh(['api', '-X', 'POST', f'repos/{repo}/actions/workflows/{file}/dispatches', '-f', 'ref=main'])


#: Seconds between looks at the started run.
POLL = 30


def watch(repo: str, after: datetime, gh: Gh = _gh, sleep: Callable[[float], None] = time.sleep) -> Run | None:
    """The net's own run created at or after `after`, once it has ended;
    None if it does not end within WATCH. Counted in looks, not read off a
    clock, so a test's sleep that returns at once ends it at once too."""
    for _ in range(int(WATCH.total_seconds() // POLL)):
        sleep(POLL)
        ours = [r for r in list_runs(repo, after - timedelta(minutes=1), gh) if r.actor == NET_ACTOR]
        done = [r for r in ours if r.status == 'completed']
        if done:
            return max(done, key=lambda r: r.created)
    return None


def _say(line: str) -> None:
    print(line)
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a', encoding='utf-8') as fh:
            fh.write(line + '\n\n')


#: Where a verdict that needs a person is written; the workflow's alert step
#: posts it under TITLE, so the net and its workflow raise one alert, not two.
ALERT_FILE = 'net-alert.md'


def _alert(body: str) -> None:
    with open(ALERT_FILE, 'w', encoding='utf-8') as fh:
        fh.write(body + '\n')


def main(argv: Sequence[str] | None = None, now: datetime | None = None, gh: Gh = _gh,
         alert: Callable[[str], None] = _alert, sleep: Callable[[float], None] = time.sleep) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('action', choices=('decide',))
    ap.add_argument('--dry-run', action='store_true', help='print the verdict; start nothing')
    args = ap.parse_args(argv)
    repo = os.environ['GITHUB_REPOSITORY']
    run_url = (f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{repo}/actions/runs/"
               f"{os.environ.get('GITHUB_RUN_ID', '')}")
    now = now or datetime.now(UTC)
    slot = current_slot(now, WORKFLOW_SLOTS['weekly-update'])
    verdict, why = decide(slot, served_on_main(repo, gh), list_runs(repo, slot, gh), now)
    _say(f'Lock safety net: {verdict}: {why}.')
    if verdict == 'retried':
        alert(f'The Weekly update\'s {slot_key(slot)} slot is still not served after the safety net '
              f'started it once more. Dispatch "NFL weekly update" by hand now (Actions, '
              f'NFL weekly update, Run workflow, branch main) and read why the runs failed.\n\nNet run: {run_url}')
        return 1
    if verdict != 'dispatch' or args.dry_run:
        return 0
    started = now
    dispatch(repo, WORKFLOW_FILE, gh)
    _say('Lock safety net: started the Weekly update once more.')
    ended = watch(repo, started, gh, sleep)
    if ended is None or ended.conclusion != 'success':
        what = 'did not end within 40 minutes' if ended is None else f'ended {ended.conclusion}'
        alert(f'The safety net re-ran the Weekly update for slot {slot_key(slot)}, and the re-run {what}. '
              f'Dispatch "NFL weekly update" by hand now and read why.\n\nNet run: {run_url}')
        return 1
    dispatch(repo, DEPLOY_FILE, gh)
    _say(f'Lock safety net: run {ended.id} succeeded; started the page build.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
