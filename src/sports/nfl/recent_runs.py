"""The last 30 runs of the jobs that run with nobody watching, for Checking
the AI's work (Stage 41 item 4, from the 2026-10-04 fourth audit).

The page already counts what Booth found on every pull request. It said
nothing about the scheduled jobs: whether Tuesday's run graded the week,
whether Thursday's locked it, whether the nightly checks passed. A reader
had to open the Actions tab to find out, and most readers never will.

Read from GitHub's public Actions API when the site is built, by
.github/workflows/deploy-pages.yml, into data/recent_runs.json -- which is
gitignored, not committed. A file every workflow committed would be a new
writer in every workflow and a commit per run; the build reads the record
GitHub already keeps.

    python -m src.sports.nfl.recent_runs --repo OWNER/NAME --out data/recent_runs.json

GITHUB_TOKEN is used when set (the deploy job's token can read Actions);
without one the anonymous limit is 60 calls an hour, and this
makes one call per workflow.

A failure to read is not a failure to build: it prints why, writes nothing,
and exits 0, and the page says the history was not read for this build. The
site is not held back because GitHub's API was slow.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from src.core.start_delay import crons as cron_lines
from src.core.start_delay import served_delay

#: The unattended jobs, by workflow file, with the name the page shows: the
#: one list, every sport's (Stage 68 item 12). The NHL's and NBA's lived in
#: src/agents/session_start.py until their pages were built; they are now.
WATCHED = {
    'nfl-weekly-update.yml': 'NFL weekly update',
    'nfl-lock-net.yml': 'NFL lock safety net',
    'nfl-weekend-refresh.yml': 'NFL weekend refresh',
    'nfl-weekly-recap.yml': 'NFL weekly recap',
    'nfl-nightly-canary.yml': 'Nightly data check',
    'nightly-mutation.yml': 'Nightly test of the tests',
    'nightly-random-order.yml': 'Nightly shuffled tests',
    'nightly-dependency-audit.yml': 'Nightly dependency audit',
    'nhl-daily.yml': 'NHL daily run',
    'nhl-canary.yml': 'NHL nightly canary',
    'nba-daily.yml': 'NBA daily run',
    'nba-canary.yml': 'NBA nightly canary',
    'line-judge-digest.yml': 'Line Judge weekly digest',
    'browser-checks.yml': 'Nightly browser checks',
    'ncaam-collect.yml': 'NCAAM results collector',
    'mlb-spring-probables.yml': 'MLB spring probables',
    'mlb-canary.yml': 'MLB nightly canary',
    'fault-drill.yml': 'Monthly fault drill',
}
#: Watched workflows that also run on pull requests: only their timed runs are
#: unattended, so only those are listed (Stage 81 item 6).
EVENT = {'browser-checks.yml': 'schedule'}
SHOWN = 30
#: The Operations page's history per job (Stage 116 item 25): its last 14 runs, from the same reads.
PER_WORKFLOW = 14
WORKFLOWS = Path(__file__).resolve().parents[3] / '.github' / 'workflows'
API = 'https://api.github.com'


def _get(url, token=None, opener=urllib.request.urlopen):
    req = urllib.request.Request(url, headers={'Accept': 'application/vnd.github+json',
                                               'User-Agent': 'nfl-model-2-recent-runs'})
    if token:
        req.add_header('Authorization', f'Bearer {token}')
    with opener(req, timeout=20) as resp:
        return json.load(resp)


def _time(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone(UTC) if value else None


def late_minutes(started, crons, event='schedule'):
    """Stage 46 item 6: minutes from the slot a run served (the latest of its
    workflow's cron times at or before its start) to its start, by the rule
    each run's own start-delay line uses (src/core/start_delay.py). None with
    no cron line, no slot, or a hand run that served none; never 0 by
    default, since 0 means on time."""
    if not started or not crons:
        return None
    delay = served_delay(list(crons), started, event)
    return None if delay is None else int(delay.total_seconds() // 60)


def row(run, shown_name, crons=()):
    """One run as the page reads it. Duration only once the run has finished."""
    started = _time(run.get('run_started_at') or run.get('created_at'))
    ended = _time(run.get('updated_at')) if run.get('status') == 'completed' else None
    return {
        'workflow': shown_name,
        'event': run.get('event'),
        'conclusion': run.get('conclusion') if run.get('status') == 'completed' else None,
        'started_utc': started.strftime('%Y-%m-%dT%H:%M:%SZ') if started else None,
        'minutes': round((ended - started).total_seconds() / 60, 1) if started and ended else None,
        'late_minutes': late_minutes(started, crons, run.get('event')),
        'url': run.get('html_url'),
    }


def fetch_all(repo, token=None, get=_get, shown=SHOWN):
    """Each WATCHED job's runs as read, newest first: one read per job, of up to `shown` runs."""
    out = {}
    for file, name in WATCHED.items():
        event = f'&event={EVENT[file]}' if file in EVENT else ''
        data = get(f'{API}/repos/{repo}/actions/workflows/{file}/runs?per_page={shown}{event}', token)
        path = WORKFLOWS / file
        crons = cron_lines(path.read_text(encoding='utf-8')) if path.exists() else []
        rows = [row(r, name, crons) for r in data.get('workflow_runs', [])]
        out[name] = sorted(rows, key=lambda r: r['started_utc'] or '', reverse=True)
    return out


#: Stage 122 item 80: each agent's own workflow, read for the time its runs take.
AGENTS = {'booth-pr-audit.yml': 'Booth', 'scout-preflight.yml': 'Scout', 'spotter.yml': 'Spotter',
          'line-judge-diagnose.yml': 'Line Judge'}


def agent_time(repo, token=None, get=_get, shown=SHOWN):
    """{agent: runs, median and total minutes} over each agent workflow's last `shown` runs that finished with
    success, so a run that stopped at once (a Dependabot pull request has no secrets to run an agent with) is
    not counted as the agent's work. An agent whose runs cannot be read is left out; the others still are."""
    out = {}
    for file, name in AGENTS.items():
        try:
            data = get(f'{API}/repos/{repo}/actions/workflows/{file}/runs?per_page={shown}', token)
        except Exception as exc:  # one agent unread is not a failure of the rest
            print(f'{name}: runs not read ({type(exc).__name__}: {exc})')
            continue
        done = [row(r, name) for r in data.get('workflow_runs', [])]
        mins = sorted(r['minutes'] for r in done if r['conclusion'] == 'success' and r['minutes'] is not None)
        if not mins:
            continue
        mid = len(mins) // 2
        median = mins[mid] if len(mins) % 2 else (mins[mid - 1] + mins[mid]) / 2
        out[name] = {'runs': len(mins), 'median_minutes': round(median, 1), 'total_minutes': round(sum(mins), 1)}
    return out


def newest(by_workflow, shown=SHOWN):
    """The `shown` most recent runs across every job, newest first."""
    rows = [r for runs in by_workflow.values() for r in runs]
    rows.sort(key=lambda r: r['started_utc'] or '', reverse=True)
    return rows[:shown]


def fetch(repo, token=None, get=_get, shown=SHOWN):
    """The `shown` most recent runs across WATCHED, newest first."""
    return newest(fetch_all(repo, token, get, shown), shown)


def main(argv=None, get=_get, now=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--repo', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args(argv)
    token = os.environ.get('GITHUB_TOKEN')
    try:
        by_workflow = fetch_all(args.repo, token, get)
        runs = newest(by_workflow)
    except Exception as exc:  # any failure to read: the build goes on without it
        print(f'recent runs not read ({type(exc).__name__}: {exc}); the page will say so')
        return 0
    now = now or datetime.now(UTC)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({'read_utc': now.strftime('%Y-%m-%dT%H:%M:%SZ'), 'runs': runs,
                               'by_workflow': {k: v[:PER_WORKFLOW] for k, v in by_workflow.items()},
                               'agents': agent_time(args.repo, token, get)},
                              indent=2) + '\n', encoding='utf-8')
    print(f'{len(runs)} recent runs written to {out}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
