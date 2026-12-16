"""Runs that failed and then passed on the same commit (Stage 117 item 37), for the Line Judge weekly digest.

A test that fails and passes on the same code is flaky, and a flaky test is worse than a missing one: it teaches
that red can be re-run away. The symptom GitHub keeps is a run of Run tests that failed on a commit and another
that passed on the same commit (a re-run, or the push after the pull request's run). This lists last week's, with
both runs' links, so the failing run's log can be read for the test that flapped.

Order-dependent failures are the nightly shuffled suite's to find (its own alert names the seed); this is the
other kind, the same order failing once and passing once.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import date, timedelta
from typing import Any

#: The workflows whose runs on one commit should agree.
WATCHED = ('run-tests.yml',)
FAILED = {'failure', 'timed_out'}

Api = Callable[[str], list[dict[str, Any]]]


def flapped(runs: Iterable[dict[str, Any]]) -> list[tuple[str, str, str]]:
    """(commit, a failed run's link, a passed run's link) for each commit with both, oldest commit first. A
    cancelled or skipped run says nothing either way."""
    by_sha: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for r in runs:
        if r.get('status') != 'completed':
            continue
        side = 'failed' if r.get('conclusion') in FAILED else 'passed' if r.get('conclusion') == 'success' else None
        if side:
            by_sha.setdefault(str(r['head_sha']), {'failed': [], 'passed': []})[side].append(r)
    out = []
    for sha, sides in by_sha.items():
        if sides['failed'] and sides['passed']:
            first = min(sides['failed'] + sides['passed'], key=lambda r: str(r.get('created_at')))
            failed = min(sides['failed'], key=lambda r: str(r.get('created_at')))
            passed = max(sides['passed'], key=lambda r: str(r.get('created_at')))
            out.append((str(first.get('created_at')), sha, str(failed.get('html_url')), str(passed.get('html_url'))))
    return [(sha, f, p) for _, sha, f, p in sorted(out)]


def flaky_lines(start: date, end: date, api: Api) -> list[str]:
    """The digest's lines for the week from `start` to `end`."""
    lines = []
    for workflow in WATCHED:
        runs = api(f'repos/{{owner}}/{{repo}}/actions/workflows/{workflow}/runs'
                   f'?per_page=100&created={start.isoformat()}..{(end + timedelta(days=1)).isoformat()}')
        for sha, failed, passed in flapped(runs):
            lines.append(f'- {workflow}, commit {sha[:8]}: [failed]({failed}), then [passed]({passed}) on the same '
                         f'code. Read the failed run for the test that flapped.')
    return lines or ['- None: no commit both failed and passed the suite last week.']
