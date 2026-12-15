"""A safety net for the NHL's and NBA's daily runs (Stage 115).

Each daily run saves the picks of the games that start before its next run, once, and never
rewrites them (src/core/day_picks.py save_once). A run that fails before it saves leaves those
games to start with no pick: the "MISSED PICKS" line and the page build's missed-slot check
(src/site/missed_slots.py) say so afterwards, when nothing can be done.

Because a saved pick is never rewritten, running the daily run again is always safe: it saves
only the games still unsaved and not yet started. So when a daily run ends without success, this
starts it once more, at once, for the same slot:

  ok        -- a run of this slot succeeded. Nothing to do.
  running   -- a run of this slot is queued or in progress; its end starts this net again.
  retried   -- the net already started one run for this slot and none succeeded. Never a second:
               an alert asks for a run by hand.
  dispatch  -- the slot's runs all ended without success: one `workflow_dispatch`, on main,
               watched to its end, then the page build (a run started with the workflow token may
               start no workflow_run of its own, as Stage 109 found for the Weekly update).

The slot is the latest of the workflow's own cron lines at or before now
(src/core/start_delay.latest_slot). The net's own run is told apart by who started it:
`github-actions[bot]`. A slot nobody started at all is left to the page build's missed-slot
check and GitHub's late copy: catching it here would need a timed start of its own (a
cron-job.org job per slot), which this does not add.

Run with: python -m src.core.day_net decide --workflow nhl-daily.yml [--dry-run]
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
from pathlib import Path

from src.core.start_delay import crons, latest_slot

#: The daily runs this net watches, by workflow file, with their `name:` (workflow_run names them so).
WORKFLOWS = {'nhl-daily.yml': 'NHL daily run', 'nba-daily.yml': 'NBA daily run'}
DEPLOY_FILE = 'deploy-pages.yml'
NET_ACTOR = 'github-actions[bot]'
WATCH = timedelta(minutes=40)
POLL = 30
ACTIVE = frozenset({'queued', 'in_progress', 'waiting', 'requested', 'pending'})
TITLE = 'Day sports: the daily-run safety net could not save the slot'
ALERT_FILE = 'net-alert.md'
ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Run:
    id: int
    status: str
    conclusion: str | None
    actor: str
    created: datetime


def decide(slot: datetime, runs: Sequence[Run]) -> tuple[str, str]:
    """(verdict, why) for `slot`, from the workflow's runs (any created before the slot are ignored)."""
    mine = [r for r in runs if r.created >= slot]
    key = slot.strftime('%Y-%m-%d %H:%M UTC')
    if any(r.status == 'completed' and r.conclusion == 'success' for r in mine):
        return 'ok', f'slot {key}: a run succeeded'
    going = [r for r in mine if r.status in ACTIVE]
    if going:
        return 'running', f'slot {key}: run {going[0].id} is {going[0].status}'
    if any(r.actor == NET_ACTOR for r in mine):
        return 'retried', f'slot {key}: the net\'s one re-run did not succeed; dispatch the run by hand'
    if not mine:
        return 'ok', f'slot {key}: no run of it yet (a slot nobody started is the missed-slot check\'s)'
    last = max(mine, key=lambda r: r.created)
    return 'dispatch', f'slot {key}: run {last.id} ended {last.conclusion}'


Gh = Callable[[list[str]], str]


def _gh(args: list[str]) -> str:
    r = subprocess.run(['gh', *args], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip())
    return r.stdout


def list_runs(repo: str, workflow: str, since: datetime, gh: Gh = _gh) -> list[Run]:
    stamp = since.strftime('%Y-%m-%dT%H:%M:%SZ')
    data = json.loads(gh(['api', f'repos/{repo}/actions/workflows/{workflow}/runs?per_page=30&created=%3E%3D{stamp}']))
    return [Run(int(x['id']), str(x['status']), x.get('conclusion'),
                str((x.get('triggering_actor') or x.get('actor') or {}).get('login', '')),
                datetime.fromisoformat(str(x['created_at']).replace('Z', '+00:00'))) for x in data['workflow_runs']]


def dispatch(repo: str, workflow: str, gh: Gh = _gh) -> None:
    gh(['api', '-X', 'POST', f'repos/{repo}/actions/workflows/{workflow}/dispatches', '-f', 'ref=main'])


def watch(repo: str, workflow: str, after: datetime, gh: Gh = _gh,
          sleep: Callable[[float], None] = time.sleep) -> Run | None:
    """The net's own run of `workflow` created at or after `after`, once ended; None within WATCH."""
    for _ in range(int(WATCH.total_seconds() // POLL)):
        sleep(POLL)
        done = [r for r in list_runs(repo, workflow, after - timedelta(minutes=1), gh)
                if r.actor == NET_ACTOR and r.status == 'completed']
        if done:
            return max(done, key=lambda r: r.created)
    return None


def slot_of(workflow: str, now: datetime) -> datetime:
    found = latest_slot(crons((ROOT / '.github' / 'workflows' / workflow).read_text(encoding='utf-8')), now)
    if found is None:
        raise ValueError(f'{workflow} has no cron slot before {now:%Y-%m-%d %H:%M}')
    return found[0]


def workflow_from_event(path: str | None) -> str | None:
    """The daily workflow a workflow_run event is about, by its file, or None."""
    if not path or not Path(path).exists():
        return None
    run = json.loads(Path(path).read_text(encoding='utf-8')).get('workflow_run') or {}
    name = Path(str(run.get('path') or '')).name
    return name if name in WORKFLOWS else None


def _say(line: str) -> None:
    print(line)
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a', encoding='utf-8') as fh:
            fh.write(line + '\n\n')


def _alert(body: str) -> None:
    with open(ALERT_FILE, 'w', encoding='utf-8') as fh:
        fh.write(body + '\n')


def main(argv: Sequence[str] | None = None, now: datetime | None = None, gh: Gh = _gh,
         alert: Callable[[str], None] = _alert, sleep: Callable[[float], None] = time.sleep) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('action', choices=('decide',))
    ap.add_argument('--workflow', help='nhl-daily.yml or nba-daily.yml; read from the workflow_run event if left out')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args(argv)
    workflow = args.workflow or workflow_from_event(os.environ.get('GITHUB_EVENT_PATH'))
    if workflow not in WORKFLOWS:
        _say(f'Daily-run safety net: nothing to do ({workflow or "no daily workflow named"}).')
        return 0
    repo = os.environ['GITHUB_REPOSITORY']
    run_url = (f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{repo}/actions/runs/"
               f"{os.environ.get('GITHUB_RUN_ID', '')}")
    now = now or datetime.now(UTC)
    slot = slot_of(workflow, now)
    verdict, why = decide(slot, list_runs(repo, workflow, slot, gh))
    name = WORKFLOWS[workflow]
    _say(f'Daily-run safety net, {name}: {verdict}: {why}.')
    if verdict == 'retried':
        alert(f'{name}: {why}. A saved pick is never rewritten, so a run by hand is safe: Actions, {name}, '
              f'Run workflow, branch main. Then read why the runs failed.\n\nNet run: {run_url}')
        return 1
    if verdict != 'dispatch' or args.dry_run:
        return 0
    dispatch(repo, workflow, gh)
    _say(f'Daily-run safety net: started {name} once more.')
    ended = watch(repo, workflow, now, gh, sleep)
    if ended is None or ended.conclusion != 'success':
        what = 'did not end within 40 minutes' if ended is None else f'ended {ended.conclusion}'
        alert(f'{name}: the safety net re-ran the {slot:%H:%M} UTC slot, and the re-run {what}. A saved pick is '
              f'never rewritten, so a run by hand is safe: Actions, {name}, Run workflow, branch main.\n\nNet run: {run_url}')
        return 1
    dispatch(repo, DEPLOY_FILE, gh)
    _say(f'Daily-run safety net: run {ended.id} succeeded; started the page build.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
