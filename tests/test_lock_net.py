"""The lock safety net (Stage 109): src/sports/nfl/lock_net.py and its workflow."""
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from src.sports.nfl import lock_net as ln
from src.sports.nfl import slot_guard
from src.sports.nfl.weekly_update import SCHEDULED_RUNS_UTC

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / '.github' / 'workflows' / 'nfl-lock-net.yml'
THU = datetime(2026, 12, 3, 11, 0, tzinfo=UTC)  # week 13's lock slot


def run(i, status='completed', conclusion='failure', actor='lifeisgreat07', minutes=1):
    return ln.Run(i, status, conclusion, actor, THU + timedelta(minutes=minutes))


def test_a_served_slot_needs_nothing():
    assert ln.decide(THU, '2026-12-03T11:00Z', [run(1, conclusion='success')], THU + timedelta(hours=1))[0] == 'served'


def test_a_failed_lock_is_dispatched():
    verdict, why = ln.decide(THU, '2026-12-01T11:00Z', [run(7)], THU + timedelta(minutes=9))
    assert verdict == 'dispatch' and 'run 7 ended failure' in why


def test_a_slot_nobody_started_is_dispatched_after_the_grace():
    assert ln.decide(THU, '2026-12-01T11:00Z', [], THU + ln.GRACE)[0] == 'dispatch'
    assert ln.decide(THU, '2026-12-01T11:00Z', [], THU + ln.GRACE - timedelta(minutes=1))[0] == 'waiting'


def test_a_running_slot_is_left_alone():
    assert ln.decide(THU, None, [run(3, status='in_progress', conclusion=None)], THU + timedelta(hours=1))[0] == 'running'


def test_the_net_re_runs_a_slot_once_only():
    runs = [run(1), run(2, actor=ln.NET_ACTOR, minutes=20)]
    verdict, why = ln.decide(THU, '2026-12-01T11:00Z', runs, THU + timedelta(hours=1))
    assert verdict == 'retried' and 'by hand' in why


def test_runs_of_an_earlier_slot_do_not_count():
    old = ln.Run(9, 'completed', 'failure', ln.NET_ACTOR, THU - timedelta(days=2))
    assert ln.decide(THU, '2026-12-01T11:00Z', [old], THU + ln.GRACE)[0] == 'dispatch'


def test_the_net_reads_the_slots_the_guard_reads():
    assert slot_guard.WORKFLOW_SLOTS['weekly-update'] == SCHEDULED_RUNS_UTC


class FakeGh:
    """The Actions API as the net sees it: a served slot, runs, dispatches."""

    def __init__(self, served, runs, after_dispatch=None):
        self.served, self.runs, self.after_dispatch = served, list(runs), after_dispatch
        self.dispatched = []

    def __call__(self, args):
        path = next(a for a in args if a.startswith('repos/'))
        if '/contents/' in path:
            if self.served is None:
                raise RuntimeError('404')
            return json.dumps({'slot': self.served, 'run_id': '1'})
        if path.endswith('/dispatches'):
            self.dispatched.append(path.split('/')[-2])
            if path.split('/')[-2] == ln.WORKFLOW_FILE and self.after_dispatch:
                self.runs.append(self.after_dispatch)
            return ''
        return json.dumps({'workflow_runs': [
            {'id': r.id, 'status': r.status, 'conclusion': r.conclusion,
             'triggering_actor': {'login': r.actor}, 'created_at': r.created.strftime('%Y-%m-%dT%H:%M:%SZ')}
            for r in self.runs]})


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setenv('GITHUB_REPOSITORY', 'o/r')
    monkeypatch.delenv('GITHUB_STEP_SUMMARY', raising=False)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_a_failed_lock_is_re_run_and_the_page_built(env):
    now = THU + timedelta(minutes=8)
    gh = FakeGh('2026-12-01T11:00Z', [run(7)], after_dispatch=ln.Run(8, 'completed', 'success', ln.NET_ACTOR, now))
    alerts = []
    assert ln.main(['decide'], now=now, gh=gh, alert=alerts.append, sleep=lambda s: None) == 0
    assert gh.dispatched == [ln.WORKFLOW_FILE, ln.DEPLOY_FILE] and not alerts


def test_a_failed_re_run_alerts_and_builds_nothing(env):
    now = THU + timedelta(minutes=8)
    gh = FakeGh('2026-12-01T11:00Z', [run(7)], after_dispatch=ln.Run(8, 'completed', 'failure', ln.NET_ACTOR, now))
    alerts = []
    assert ln.main(['decide'], now=now, gh=gh, alert=alerts.append, sleep=lambda s: None) == 1
    assert gh.dispatched == [ln.WORKFLOW_FILE]
    assert len(alerts) == 1 and 're-run ended failure' in alerts[0]


def test_a_re_run_that_never_ends_is_given_up_after_the_watch(env):
    now = THU + timedelta(minutes=8)
    gh = FakeGh('2026-12-01T11:00Z', [run(7)],
                after_dispatch=ln.Run(8, 'in_progress', None, ln.NET_ACTOR, now))
    alerts, slept = [], []
    assert ln.main(['decide'], now=now, gh=gh, alert=alerts.append, sleep=slept.append) == 1
    assert sum(slept) == ln.WATCH.total_seconds()
    assert gh.dispatched == [ln.WORKFLOW_FILE] and 'did not end within 40 minutes' in alerts[0]


def test_a_second_failure_is_never_re_run(env):
    now = THU + timedelta(hours=1)
    gh = FakeGh('2026-12-01T11:00Z', [run(7), run(8, actor=ln.NET_ACTOR, minutes=10)])
    alerts = []
    assert ln.main(['decide'], now=now, gh=gh, alert=alerts.append, sleep=lambda s: None) == 1
    assert gh.dispatched == [] and 'by hand' in alerts[0]


def test_a_dry_run_starts_nothing(env):
    gh = FakeGh('2026-12-01T11:00Z', [run(7)])
    assert ln.main(['decide', '--dry-run'], now=THU + timedelta(minutes=8), gh=gh, alert=print,
                   sleep=lambda s: None) == 0
    assert gh.dispatched == []


def test_the_alert_file_is_what_the_workflow_posts(env):
    ln._alert('why')
    assert (env / ln.ALERT_FILE).read_text(encoding='utf-8') == 'why\n'
    assert f'--body-file {ln.ALERT_FILE}' in WORKFLOW.read_text(encoding='utf-8')


def test_the_workflow_watches_the_weekly_update_by_its_name():
    text = WORKFLOW.read_text(encoding='utf-8')
    weekly = (ROOT / '.github' / 'workflows' / ln.WORKFLOW_FILE).read_text(encoding='utf-8')
    name = re.search(r'^name: (.+)$', weekly, re.M).group(1).strip()
    assert f'workflows: ["{name}"]' in text
    assert 'actions: write' in text
    assert (ROOT / '.github' / 'workflows' / ln.DEPLOY_FILE).exists()
    assert 'workflow_dispatch:' in (ROOT / '.github' / 'workflows' / ln.DEPLOY_FILE).read_text(encoding='utf-8')


def test_the_net_looks_after_each_slot_within_the_hour():
    """Its own timed looks (cron-job.org's, then GitHub's) are 45 minutes after
    each Weekly update slot, past GRACE, so a slot nobody started is seen."""
    text = WORKFLOW.read_text(encoding='utf-8')
    looks = re.findall(r"cron: '(\d+) (\d+) \* \* (\d)'", text)
    assert sorted((int(d) - 1, int(h), int(m)) for m, h, d in looks) == [
        (wd, h, m + 45) for wd, h, m in SCHEDULED_RUNS_UTC]
    assert timedelta(minutes=45) > ln.GRACE
