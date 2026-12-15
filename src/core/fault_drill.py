"""The monthly fault drill (Stage 116 item 27): the alert path, tested on purpose and in public.

Every unattended job reports trouble the same way: `src/core/alerts.py` opens an issue, comments on it while the
trouble lasts, and closes it when a run recovers. The unit tests check that code against a fake `gh`. Nothing
checked that the real path still works: that the runner's token can still open and close issues, that `gh` still
reads the way the code expects, that the title match still finds the issue it opened. If that path broke, every
job would go on failing in silence, which is the one failure an alert cannot report.

Once a month this raises a real alert with its own title, checks the issue is open, resolves it the way a recovered
run does, and checks it is closed. Each step that does not happen is a finding, and any finding fails the run: the
run shows red on the Operations page (src/site/ops.py, its "Monthly fault drill" row) and GitHub mails the repository's
owner about the failed run, a route that does not depend on the path being tested. The drill's issue is listed with
the other alerts on that page, titled as a drill.

    python -m src.core.fault_drill        (GH_TOKEN and GH_REPO set, as in .github/workflows/fault-drill.yml)
"""
from __future__ import annotations

import subprocess
import sys
from datetime import UTC, datetime

from src.core import alerts

TITLE = 'Fault drill: the alert path, tested on purpose'


def drill(run: alerts.Run = subprocess.run, now: datetime | None = None) -> list[str]:
    """Raise, find, resolve and look again for the drill's alert. Returns what did not happen; empty is a pass."""
    when = (now or datetime.now(UTC)).strftime('%Y-%m-%d %H:%M UTC')
    problems: list[str] = []
    if alerts.find_open_issue(TITLE, run) is not None:
        # A drill issue left open (last month's run stopped half way): close it first, or this one would only comment.
        alerts.close_open_issue(TITLE, 'Closed before a new drill: the last drill did not finish.', run)
    action, ref = alerts.open_or_comment(
        TITLE, f'This is the monthly fault drill ({when}), not a fault. It checks that a job can still open an alert '
               f'and that a recovered run can still close one (src/core/fault_drill.py). It closes itself.', run)
    if action != 'opened':
        problems.append(f'the drill alert was not opened as a new issue ({action} {ref})')
    number = alerts.find_open_issue(TITLE, run)
    if number is None:
        problems.append('the drill alert was opened but is not found open by its title, so a recovered run '
                        'could not close a real one')
        return problems
    closed = alerts.close_open_issue(TITLE, f'The drill passed its first half at {when}: opened and found. Closing '
                                            f'it as a recovered run would.', run)
    if closed != number:
        problems.append(f'resolving closed {closed}, not the drill issue {number}')
    if alerts.find_open_issue(TITLE, run) is not None:
        problems.append('the drill alert is still open after it was resolved')
    return problems


def main(argv: list[str] | None = None, run: alerts.Run = subprocess.run) -> int:
    try:
        problems = drill(run)
    except Exception as exc:  # gh missing, the token refused: the path is broken, which is the finding
        problems = [f'the alert path raised {type(exc).__name__}: {exc}']
    for p in problems:
        print(f'FAULT DRILL: {p}')
    if not problems:
        print('Fault drill passed: an alert was opened, found, resolved and found closed.')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
