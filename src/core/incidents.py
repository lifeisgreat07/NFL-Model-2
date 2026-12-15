"""The incident log (Stage 116 item 28): every alert the unattended runs opened in the last 90 days, read when the
site is built, for the Operations page.

Each alert is an issue that `src/core/alerts.py` opened, marked in its body with an alert key
(`<!-- alert-key: ... -->`). This reads them from GitHub's issues API, open and closed, and keeps what the page shows:
the title, when it was opened and closed, and its link. (Not how often it fired: an issue's comments mix repeats of
the alert with the note that closes it.) Nothing is committed:
the file is gitignored and the build reads it, as `src/sports/nfl/recent_runs.py` does for the runs.

    python -m src.core.incidents --repo OWNER/NAME --out data/incidents.json

A failure to read is not a failure to build: it prints why, writes nothing and exits 0, and the page says the log was
not read for this build.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from src.core.alerts import KEY_MARK

#: How far back the log goes.
DAYS = 90
#: Issues read per page, and the most pages read: 300 issues is more than 90 days have held.
PER_PAGE = 100
MAX_PAGES = 3
API = 'https://api.github.com'

Getter = Callable[[str, 'str | None'], Any]


def _get(url: str, token: str | None = None) -> Any:
    req = urllib.request.Request(url, headers={'Accept': 'application/vnd.github+json',
                                               'User-Agent': 'nfl-model-2-incidents'})
    if token:
        req.add_header('Authorization', f'Bearer {token}')
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.load(resp)


def _time(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone(UTC) if value else None


def entry(issue: dict[str, Any]) -> dict[str, Any] | None:
    """One alert as the page reads it, or None for an issue no alert opened (no key in its body) and for a pull
    request (the issues API lists those too)."""
    if 'pull_request' in issue or not KEY_MARK.search(issue.get('body') or ''):
        return None
    opened, closed = _time(issue.get('created_at')), _time(issue.get('closed_at'))
    return {'number': issue['number'], 'title': issue.get('title', ''),
            'opened_utc': opened.strftime('%Y-%m-%dT%H:%M:%SZ') if opened else None,
            'closed_utc': closed.strftime('%Y-%m-%dT%H:%M:%SZ') if closed else None, 'url': issue.get('html_url')}


def fetch(repo: str, now: datetime, token: str | None = None, get: Getter = _get) -> list[dict[str, Any]]:
    """The alerts opened in the last DAYS days, newest first."""
    since = now - timedelta(days=DAYS)
    out: list[dict[str, Any]] = []
    for page in range(1, MAX_PAGES + 1):
        batch = get(f'{API}/repos/{repo}/issues?state=all&sort=created&direction=desc'
                    f'&per_page={PER_PAGE}&page={page}', token)
        for issue in batch:
            opened = _time(issue.get('created_at'))
            if opened is not None and opened < since:
                return out
            e = entry(issue)
            if e is not None:
                out.append(e)
        if len(batch) < PER_PAGE:
            break
    return out


def main(argv: list[str] | None = None, get: Getter = _get, now: datetime | None = None) -> int:
    ap = argparse.ArgumentParser(description='Read the last 90 days of alerts for the Operations page')
    ap.add_argument('--repo', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args(argv)
    now = now or datetime.now(UTC)
    try:
        alerts = fetch(args.repo, now, os.environ.get('GITHUB_TOKEN'), get)
    except Exception as exc:  # any failure to read: the build goes on without it
        print(f'incidents not read ({type(exc).__name__}: {exc}); the page will say so')
        return 0
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({'read_utc': now.strftime('%Y-%m-%dT%H:%M:%SZ'), 'days': DAYS, 'alerts': alerts},
                              indent=2) + '\n', encoding='utf-8')
    print(f'{len(alerts)} alerts of the last {DAYS} days written to {out}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
