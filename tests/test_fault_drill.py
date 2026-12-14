"""The monthly fault drill (Stage 116 item 27, src/core/fault_drill.py): a real alert raised, found, resolved and
found closed, against a fake `gh` that keeps a list of issues the way GitHub does.

Run with: pytest tests/test_fault_drill.py -v
"""
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from src.core import fault_drill
from src.sports.nfl import recent_runs

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2027, 1, 1, 9, 17, tzinfo=UTC)


class FakeGitHub:
    """`gh issue list/create/comment/close` over an in-memory list. `broken` names a verb that silently does
    nothing, as a token that lost a permission or a changed CLI would."""

    def __init__(self, broken=None, open_titles=()):
        self.issues = [{'number': 100 + i, 'title': t, 'state': 'open'} for i, t in enumerate(open_titles)]
        self.broken = broken
        self.calls = []

    def __call__(self, cmd, input=None, capture_output=True, text=True):
        verb = cmd[2]
        self.calls.append(verb)
        out = ''
        if verb != self.broken:
            if verb == 'list':
                out = json.dumps([{'number': i['number'], 'title': i['title']} for i in self.issues if i['state'] == 'open'])
            elif verb == 'create':
                n = 200 + len(self.issues)
                self.issues.append({'number': n, 'title': cmd[cmd.index('--title') + 1], 'state': 'open', 'body': input})
                out = f'https://github.com/o/r/issues/{n}\n'
            elif verb == 'close':
                next(i for i in self.issues if i['number'] == int(cmd[3]))['state'] = 'closed'
        return subprocess.CompletedProcess(cmd, 0, out, '')


def test_a_working_alert_path_passes_and_leaves_the_drill_closed():
    gh = FakeGitHub()
    assert fault_drill.drill(gh, NOW) == []
    drill = [i for i in gh.issues if i['title'] == fault_drill.TITLE]
    assert len(drill) == 1 and drill[0]['state'] == 'closed'
    assert 'not a fault' in drill[0]['body'] and '2027-01-01 09:17 UTC' in drill[0]['body']


def test_an_alert_that_cannot_be_opened_is_the_finding():
    problems = fault_drill.drill(FakeGitHub(broken='create'), NOW)
    assert any('not found open' in p for p in problems)


def test_an_alert_that_cannot_be_closed_is_the_finding():
    problems = fault_drill.drill(FakeGitHub(broken='close'), NOW)
    assert problems == ['the drill alert is still open after it was resolved']


def test_a_drill_left_open_last_month_is_closed_before_this_one():
    gh = FakeGitHub(open_titles=[fault_drill.TITLE])
    assert fault_drill.drill(gh, NOW) == []
    assert [i['state'] for i in gh.issues if i['title'] == fault_drill.TITLE] == ['closed', 'closed']


def test_a_broken_path_fails_the_run_and_a_working_one_passes(capsys):
    def no_gh(cmd, **kw):
        raise FileNotFoundError('gh')
    assert fault_drill.main([], run=no_gh) == 1
    assert 'FAULT DRILL: the alert path raised FileNotFoundError' in capsys.readouterr().out
    assert fault_drill.main([], run=FakeGitHub()) == 0


def test_the_drill_runs_monthly_and_shows_on_the_operations_page():
    wf = (ROOT / '.github' / 'workflows' / 'fault-drill.yml').read_text(encoding='utf-8')
    assert "cron: '17 9 1 * *'" in wf and 'python -m src.core.fault_drill' in wf
    assert recent_runs.WATCHED['fault-drill.yml'] == 'Monthly fault drill'
