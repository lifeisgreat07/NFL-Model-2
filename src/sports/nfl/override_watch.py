"""
Tell a person when a QB override pull request is waiting to merge (Stage 81 item 1).

The Weekly update locks a week's picks on Thursday at 11:00 UTC and reads only the
override files already on `main` (`load_qb_overrides`). Mark's QB routine opens its
pull request on Wednesday at 22:00 UTC, so the window to merge it is about thirteen
hours, most of them overnight. In 2026 weeks 7 and 8 it closed with #530 and #542
still open, and the picks locked with Jalen Hurts, out for the season, as PHI's
starter. Nothing had said the pull request was waiting.

This runs on the pull request's own events rather than on a schedule: GitHub's
cron starts hours late (see `docs/traps.md`), and an issue opened the moment the
pull request appears gives the most time before the lock. When the pull request
is merged or closed, the issue is closed with a comment saying which.

One issue per week, titled by season and week, so a second pull request for the
same week comments on it rather than opening a twin (`src/core/alerts.py`).

    python -m src.sports.nfl.override_watch --event opened --pr 549 \
        --url https://github.com/o/r/pull/549 --merged false --files-file files.txt

Stage 81 item 2: after the Weekly update locks, `--after-lock --season S` looks
for an override pull request that is still open for a week whose picks are now
saved, and raises "NFL: <season> week <N> locked while its QB override was
unmerged". The lock is final, so this cannot change a pick; it makes the cost
visible the same morning instead of when someone reads the week's QB notes.

    python -m src.sports.nfl.override_watch --after-lock --season 2026

Stage 106 (2026 week 13: the routine cited two sites not on the source list,
the check failed, and nothing said so but a red check on the pull request):

- `--check-event FILE` runs from nfl-override-check-alert.yml when the override
  check finishes with a failure. It comments on the week's waiting issue that
  the pull request will NOT merge itself, so the cost is visible before the
  lock, not after it.
- `--before-lock --season S` runs from every Weekly update. For an open
  override pull request for a week it HOLDS, it comments the exact run that
  will lock it (`weekly_update.expected_lock_run`), and says whether the check
  is failing. First it closes any waiting issue whose week has no open override
  pull request left: a merge made by nfl-override-automerge.yml uses the
  workflow token, whose events start no workflow, so the watch never sees it
  (#816 and #846 both merged that way and left #817 and #847 open).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any

from src.core import alerts
from src.sports.nfl.paths import PRED_DIR

OVERRIDE_PATH = re.compile(r'^data/nfl/qb_overrides/(\d{4})_week(\d{1,2})\.json$')
OPENING = frozenset({'opened', 'reopened'})
WAITING = re.compile(r'^NFL: (\d{4}) week (\d{1,2}) QB override waiting to merge$')
#: `name:` in nfl-override-check.yml; nfl-override-check-alert.yml triggers on it.
CHECK_WORKFLOW = 'NFL QB override check'


def override_weeks(paths: Iterable[str]) -> list[tuple[int, int]]:
    """(season, week) for every override file the pull request touches, sorted."""
    weeks = set()
    for p in paths:
        m = OVERRIDE_PATH.match(p.strip())
        if m:
            weeks.add((int(m.group(1)), int(m.group(2))))
    return sorted(weeks)


def title(season: int, week: int) -> str:
    return f'NFL: {season} week {week} QB override waiting to merge'


def opened_body(season: int, week: int, pr: int, url: str) -> str:
    return (
        f'Pull request #{pr} ({url}) adds QB overrides for {season} week {week}.\n\n'
        'The Weekly update locks the week at its lock run, **Thursday 11:00 UTC** for most weeks '
        '(Tuesday 11:00 UTC for a week that opens on Wednesday or Thanksgiving), and reads only '
        'override files already merged into `main`. A run that holds the week comments here with '
        'the exact lock time. If this pull request is still open then, every override in it '
        "is ignored and the picks lock with the schedule's listed starter. That is what happened in "
        'weeks 7 and 8 (#530, #542).\n\n'
        'To act on it: open the pull request, read Booth\'s audit comment, and merge it if the '
        'overrides are right. This issue closes itself when the pull request is merged or closed.'
    )


def closed_body(pr: int, merged: bool) -> str:
    if merged:
        return f'#{pr} was merged, so its overrides are on `main` for the next lock. Closing.'
    return (f'#{pr} was closed without merging, so its overrides will not be used. Closing; '
            'a new override pull request for the week opens a fresh issue.')


def handle(event: str, pr: int, url: str, merged: bool, paths: Iterable[str],
           run: alerts.Run = subprocess.run) -> list[str]:
    """Act on one pull request event. Returns one line per week acted on."""
    done = []
    for season, week in override_weeks(paths):
        t = title(season, week)
        if event in OPENING:
            action, ref = alerts.open_or_comment(t, opened_body(season, week, pr, url), run)
            done.append(f'{action}: {ref} ({t})')
        elif event == 'closed':
            number = alerts.close_open_issue(t, closed_body(pr, merged), run)
            done.append(f'closed: {number} ({t})' if number is not None else f'no open issue ({t})')
    return done


def locked_title(season: int, week: int) -> str:
    return f'NFL: {season} week {week} locked while its QB override was unmerged'


def locked_while_open(season: int, open_prs: Iterable[dict[str, Any]], pred_dir: Path = PRED_DIR) -> list[tuple[int, int, str]]:
    """(week, pr number, url) for every open pull request carrying an override
    for a week of `season` whose locked picks file already exists."""
    found = []
    for pr in open_prs:
        paths = [f.get('path', '') for f in pr.get('files') or []]
        for s, week in override_weeks(paths):
            if s == season and (pred_dir / f'{season}_week{week}.json').exists():
                found.append((week, int(pr['number']), str(pr.get('url', ''))))
    return sorted(found)


def after_lock(season: int, run: alerts.Run = subprocess.run, pred_dir: Path = PRED_DIR) -> list[str]:
    out = run(['gh', 'pr', 'list', '--state', 'open', '--limit', '100', '--json', 'number,url,files'],
              capture_output=True, text=True)
    if out.returncode:
        raise RuntimeError(f'gh pr list failed: {(out.stderr or out.stdout).strip()}')
    lines = []
    for week, number, url in locked_while_open(season, json.loads(out.stdout or '[]'), pred_dir):
        body = (f'Week {week} of {season} is locked, and pull request #{number} ({url}) with its QB '
                'overrides was still open, so the picks were made without them. A lock is never '
                'rewritten. Merge or close the pull request; the week\'s QB notes on the page say '
                'which starter each pick used.')
        action, ref = alerts.open_or_comment(locked_title(season, week), body, run)
        lines.append(f'{action}: {ref} ({locked_title(season, week)})')
    return lines


def _gh_json(run: alerts.Run, args: list[str]) -> Any:
    out = run(['gh', *args], capture_output=True, text=True)
    if out.returncode:
        raise RuntimeError(f"gh {' '.join(args[:2])} failed: {(out.stderr or out.stdout).strip()}")
    return json.loads(out.stdout or 'null')


def check_failed_body(pr: int, url: str, run_url: str) -> str:
    return (f'The QB override check FAILED on pull request #{pr} ({url}), so it **will not merge '
            'itself**, and the lock ignores an override that is not on `main`. Open the check '
            f'({run_url}): it names each problem, most often a source that is not a team site or an '
            'outlet in `data/nfl/qb_override_sources.json`. Fix it and push to the pull request; the '
            'check runs again on the push.')


def check_event(event: dict[str, Any], run: alerts.Run = subprocess.run) -> list[str]:
    """Act on the override check's workflow_run event: on a failure for an open pull
    request, comment on (or open) each of its weeks' waiting issues."""
    wr = event.get('workflow_run') or {}
    if wr.get('conclusion') != 'failure' or wr.get('event') != 'pull_request':
        return []
    lines = []
    for ref in wr.get('pull_requests') or []:
        number = int(ref['number'])
        info = _gh_json(run, ['pr', 'view', str(number), '--json', 'url,state,files'])
        if info.get('state') != 'OPEN':
            continue
        url = str(info.get('url', ''))
        for season, week in override_weeks(f.get('path', '') for f in info.get('files') or []):
            body = check_failed_body(number, url, str(wr.get('html_url', '')))
            action, issue = alerts.open_or_comment(title(season, week), body, run)
            lines.append(f'{action}: {issue} ({title(season, week)})')
    return lines


def check_failing(pr: dict[str, Any]) -> bool:
    """True when the pull request's latest override check concluded in failure."""
    return any(c.get('workflowName') == CHECK_WORKFLOW and str(c.get('conclusion', '')).upper() == 'FAILURE'
               for c in pr.get('statusCheckRollup') or [])


def held_while_open(season: int, open_prs: Iterable[dict[str, Any]],
                    pred_dir: Path = PRED_DIR) -> list[tuple[int, int, str, bool]]:
    """(week, pr number, url, check failing) for every open pull request carrying an
    override for a week of `season` that has a preview and no lock yet."""
    found = []
    for pr in open_prs:
        paths = [f.get('path', '') for f in pr.get('files') or []]
        for s, week in override_weeks(paths):
            name = f'{season}_week{week}.json'
            if s == season and (pred_dir / 'preview' / name).exists() and not (pred_dir / name).exists():
                found.append((week, int(pr['number']), str(pr.get('url', '')), check_failing(pr)))
    return sorted(found)


def lock_time(season: int, week: int) -> Any:
    """The run that will lock the week, from the real schedule (None when none would)."""
    import pandas as pd

    from src.sports.nfl.data_loader import load_schedule
    from src.sports.nfl.weekly_update import expected_lock_run
    sched = load_schedule(season)
    return expected_lock_run(sched[sched['week'] == week], pd.Timestamp.now(tz='UTC'))


def held_body(season: int, week: int, number: int, url: str, failing: bool, lock: Any) -> str:
    when = f'**{lock:%a %Y-%m-%d %H:%M} UTC**' if lock is not None else 'its lock run (it could not be worked out)'
    body = (f'Week {week} of {season} was held, not locked, by this Weekly update. It locks at {when}, and '
            f'pull request #{number} ({url}) with its QB overrides is still open. If it is still open then, '
            'its overrides are ignored.')
    if failing:
        body += (' Its override check is FAILING, so it will not merge itself: open the check, fix what it '
                 'names, and push.')
    return body


def stale_waiting(open_issues: Iterable[dict[str, Any]], open_prs: Iterable[dict[str, Any]]) -> list[tuple[int, int]]:
    """(season, week) of every open waiting issue with no open override pull request for its week."""
    live: set[tuple[int, int]] = set()
    for pr in open_prs:
        live |= set(override_weeks(f.get('path', '') for f in pr.get('files') or []))
    found = set()
    for issue in open_issues:
        m = WAITING.match(str(issue.get('title', '')))
        if m and (int(m.group(1)), int(m.group(2))) not in live:
            found.add((int(m.group(1)), int(m.group(2))))
    return sorted(found)


def stale_body(season: int, week: int) -> str:
    return (f'No QB override pull request for {season} week {week} is open any more: it was merged or '
            'closed. A merge made by the auto-merge workflow starts no other workflow, so the watch never '
            'saw it close. Closing.')


def before_lock(season: int, run: alerts.Run = subprocess.run, pred_dir: Path = PRED_DIR,
                lock: Callable[[int, int], Any] = lock_time) -> list[str]:
    prs = _gh_json(run, ['pr', 'list', '--state', 'open', '--limit', '100', '--json',
                         'number,url,files,statusCheckRollup']) or []
    lines = []
    issues = _gh_json(run, ['issue', 'list', '--state', 'open', '--limit', '200', '--json', 'number,title']) or []
    for s, week in stale_waiting(issues, prs):
        number = alerts.close_open_issue(title(s, week), stale_body(s, week), run)
        if number is not None:
            lines.append(f'closed: {number} ({title(s, week)})')
    for week, number, url, failing in held_while_open(season, prs, pred_dir):
        try:
            at = lock(season, week)
        except Exception as exc:  # a schedule that cannot be read still leaves the reminder
            print(f'week {week}: the lock time could not be worked out ({type(exc).__name__}: {exc})',
                  file=sys.stderr)
            at = None
        action, issue = alerts.open_or_comment(title(season, week),
                                               held_body(season, week, number, url, failing, at), run)
        lines.append(f'{action}: {issue} ({title(season, week)})')
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description='Alert while a QB override pull request is open.')
    ap.add_argument('--after-lock', action='store_true', help='check for overrides left open at the lock')
    ap.add_argument('--before-lock', action='store_true',
                    help='remind an open override of a held week of its lock; close waiting issues left behind')
    ap.add_argument('--check-event', help="the override check's workflow_run event file")
    ap.add_argument('--season', type=int)
    ap.add_argument('--event')
    ap.add_argument('--pr', type=int)
    ap.add_argument('--url')
    ap.add_argument('--merged', choices=('true', 'false'))
    ap.add_argument('--files-file')
    args = ap.parse_args(argv)
    if args.check_event:
        lines = check_event(json.loads(Path(args.check_event).read_text(encoding='utf-8')))
        print('\n'.join(lines) if lines else 'Nothing to say: the check passed, or its pull request is closed.')
        return 0
    if args.before_lock:
        if args.season is None:
            ap.error('--before-lock needs --season')
        lines = before_lock(args.season)
        print('\n'.join(lines) if lines else f'No QB override pull request is open for a held {args.season} week.')
        return 0
    if args.after_lock:
        if args.season is None:
            ap.error('--after-lock needs --season')
        lines = after_lock(args.season)
        print('\n'.join(lines) if lines else f'No QB override pull request was open for a locked {args.season} week.')
        return 0
    if None in (args.event, args.pr, args.url, args.merged, args.files_file):
        ap.error('--event, --pr, --url, --merged and --files-file are required without --after-lock')
    paths = Path(args.files_file).read_text(encoding='utf-8').splitlines()
    lines = handle(args.event, args.pr, args.url, args.merged == 'true', paths)
    if not lines:
        print(f'#{args.pr} touches no override file this watch reads', file=sys.stderr)
    for line in lines:
        print(line)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
