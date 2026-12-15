"""Runs that failed and then passed on the same commit (Stage 117 item 37, src/core/flaky.py).

Run with: pytest tests/test_flaky.py -v
"""
from datetime import date

from src.core import flaky


def run(sha, conclusion, at, n, status='completed'):
    return {'head_sha': sha, 'conclusion': conclusion, 'status': status, 'created_at': at, 'html_url': f'u{n}'}


def test_a_commit_that_failed_and_then_passed_is_listed_once_with_both_runs():
    runs = [run('b' * 40, 'success', '2026-12-08T10:00:00Z', 1),
            run('a' * 40, 'failure', '2026-12-07T10:00:00Z', 2), run('a' * 40, 'success', '2026-12-07T11:00:00Z', 3),
            run('a' * 40, 'success', '2026-12-07T12:00:00Z', 4),
            run('c' * 40, 'timed_out', '2026-12-09T10:00:00Z', 5), run('c' * 40, 'success', '2026-12-09T10:30:00Z', 6)]
    assert flaky.flapped(runs) == [('a' * 40, 'u2', 'u4'), ('c' * 40, 'u5', 'u6')]


def test_a_cancelled_or_unfinished_run_says_nothing():
    runs = [run('a' * 40, 'cancelled', '2026-12-07T10:00:00Z', 1), run('a' * 40, 'success', '2026-12-07T11:00:00Z', 2),
            run('b' * 40, None, '2026-12-07T10:00:00Z', 3, status='in_progress'),
            run('b' * 40, 'success', '2026-12-07T11:00:00Z', 4),
            run('d' * 40, 'failure', '2026-12-07T10:00:00Z', 5), run('d' * 40, 'failure', '2026-12-07T11:00:00Z', 6)]
    assert flaky.flapped(runs) == [], 'a commit that only failed is broken, not flaky'


def test_the_digest_lines_read_last_weeks_runs_and_say_none_when_there_were_none():
    asked = []

    def api(path):
        asked.append(path)
        return [run('a' * 40, 'failure', '2026-12-07T10:00:00Z', 1), run('a' * 40, 'success', '2026-12-07T11:00:00Z', 2)]
    lines = flaky.flaky_lines(date(2026, 12, 7), date(2026, 12, 13), api)
    assert asked == ['repos/{owner}/{repo}/actions/workflows/run-tests.yml/runs?per_page=100&created=2026-12-07..2026-12-14']
    assert lines == ['- run-tests.yml, commit aaaaaaaa: [failed](u1), then [passed](u2) on the same code. '
                     'Read the failed run for the test that flapped.']
    assert flaky.flaky_lines(date(2026, 12, 7), date(2026, 12, 13), lambda p: []) == \
        ['- None: no commit both failed and passed the suite last week.']
