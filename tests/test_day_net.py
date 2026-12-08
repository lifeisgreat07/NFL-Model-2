"""The day sports' daily-run safety net (Stage 115): src/core/day_net.py and its workflow."""
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from src.core import day_net as dn

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / '.github' / 'workflows' / 'day-net.yml'
SLOT = datetime(2026, 12, 7, 21, 0, tzinfo=UTC)  # the NHL's 21:00 UTC slot


def run(i, status='completed', conclusion='failure', actor='lifeisgreat07', minutes=1):
    return dn.Run(i, status, conclusion, actor, SLOT + timedelta(minutes=minutes))


def test_a_slot_with_a_successful_run_needs_nothing():
    assert dn.decide(SLOT, [run(1), run(2, conclusion='success', minutes=30)])[0] == 'ok'


def test_a_failed_run_is_dispatched_once():
    verdict, why = dn.decide(SLOT, [run(7)])
    assert verdict == 'dispatch' and 'run 7 ended failure' in why


def test_a_running_slot_is_left_alone():
    assert dn.decide(SLOT, [run(7), run(8, status='in_progress', conclusion=None, minutes=5)])[0] == 'running'


def test_the_net_never_re_runs_a_slot_twice():
    verdict, why = dn.decide(SLOT, [run(7), run(8, actor=dn.NET_ACTOR, minutes=10)])
    assert verdict == 'retried' and 'by hand' in why


def test_runs_of_an_earlier_slot_do_not_count():
    earlier = dn.Run(5, 'completed', 'success', 'lifeisgreat07', SLOT - timedelta(hours=7))
    assert dn.decide(SLOT, [earlier, run(7)])[0] == 'dispatch'


def test_a_slot_nobody_started_is_left_to_the_missed_slot_check():
    assert dn.decide(SLOT, [])[0] == 'ok'


@pytest.mark.parametrize('workflow, now, want', [
    ('nhl-daily.yml', datetime(2026, 12, 7, 21, 40, tzinfo=UTC), datetime(2026, 12, 7, 21, 0, tzinfo=UTC)),
    ('nhl-daily.yml', datetime(2026, 12, 8, 13, 59, tzinfo=UTC), datetime(2026, 12, 7, 21, 0, tzinfo=UTC)),
    ('nba-daily.yml', datetime(2026, 12, 7, 21, 45, tzinfo=UTC), datetime(2026, 12, 7, 21, 30, tzinfo=UTC)),
])
def test_the_slot_is_the_workflows_own_latest_cron_line(workflow, now, want):
    assert dn.slot_of(workflow, now) == want


def test_the_workflow_is_read_from_the_event(tmp_path):
    event = tmp_path / 'event.json'
    event.write_text(json.dumps({'workflow_run': {'path': '.github/workflows/nba-daily.yml'}}), encoding='utf-8')
    assert dn.workflow_from_event(str(event)) == 'nba-daily.yml'
    event.write_text(json.dumps({'workflow_run': {'path': '.github/workflows/nfl-weekly-update.yml'}}), encoding='utf-8')
    assert dn.workflow_from_event(str(event)) is None
    assert dn.workflow_from_event(None) is None


class FakeGh:
    def __init__(self, runs, after_dispatch=None):
        self.runs, self.after_dispatch, self.dispatched = list(runs), after_dispatch, []

    def __call__(self, args):
        path = next(a for a in args if a.startswith('repos/'))
        if path.endswith('/dispatches'):
            self.dispatched.append(path.split('/')[-2])
            if self.after_dispatch and path.split('/')[-2] != dn.DEPLOY_FILE:
                self.runs.append(self.after_dispatch)
            return ''
        return json.dumps({'workflow_runs': [
            {'id': r.id, 'status': r.status, 'conclusion': r.conclusion, 'triggering_actor': {'login': r.actor},
             'created_at': r.created.strftime('%Y-%m-%dT%H:%M:%SZ')} for r in self.runs]})


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setenv('GITHUB_REPOSITORY', 'o/r')
    monkeypatch.delenv('GITHUB_STEP_SUMMARY', raising=False)
    monkeypatch.delenv('GITHUB_EVENT_PATH', raising=False)
    monkeypatch.chdir(tmp_path)


NOW = SLOT + timedelta(minutes=12)


def test_a_failed_run_is_re_run_and_the_page_built(env):
    gh = FakeGh([run(7)], after_dispatch=dn.Run(8, 'completed', 'success', dn.NET_ACTOR, NOW))
    alerts = []
    assert dn.main(['decide', '--workflow', 'nhl-daily.yml'], now=NOW, gh=gh, alert=alerts.append,
                   sleep=lambda s: None) == 0
    assert gh.dispatched == ['nhl-daily.yml', dn.DEPLOY_FILE] and not alerts


def test_a_failed_re_run_alerts_and_builds_nothing(env):
    # The NBA's slot is 21:30 UTC: its failed run starts a minute after.
    gh = FakeGh([run(7, minutes=31)], after_dispatch=dn.Run(8, 'completed', 'failure', dn.NET_ACTOR, NOW))
    alerts = []
    assert dn.main(['decide', '--workflow', 'nba-daily.yml'], now=SLOT.replace(minute=40), gh=gh,
                   alert=alerts.append, sleep=lambda s: None) == 1
    assert gh.dispatched == ['nba-daily.yml'] and 'NBA daily run' in alerts[0] and 'ended failure' in alerts[0]


def test_a_re_run_that_never_ends_is_given_up(env):
    gh = FakeGh([run(7)], after_dispatch=dn.Run(8, 'in_progress', None, dn.NET_ACTOR, NOW))
    alerts, slept = [], []
    assert dn.main(['decide', '--workflow', 'nhl-daily.yml'], now=NOW, gh=gh, alert=alerts.append,
                   sleep=slept.append) == 1
    assert sum(slept) == dn.WATCH.total_seconds() and 'did not end within 40 minutes' in alerts[0]


def test_a_second_failure_asks_for_a_run_by_hand(env):
    gh = FakeGh([run(7), run(8, actor=dn.NET_ACTOR, minutes=10)])
    alerts = []
    assert dn.main(['decide', '--workflow', 'nhl-daily.yml'], now=NOW, gh=gh, alert=alerts.append,
                   sleep=lambda s: None) == 1
    assert gh.dispatched == [] and 'Run workflow' in alerts[0]


def test_a_dry_run_or_an_unknown_workflow_starts_nothing(env):
    gh = FakeGh([run(7)])
    assert dn.main(['decide', '--workflow', 'nhl-daily.yml', '--dry-run'], now=NOW, gh=gh, alert=print,
                   sleep=lambda s: None) == 0
    assert dn.main(['decide'], now=NOW, gh=gh, alert=print, sleep=lambda s: None) == 0
    assert gh.dispatched == []


def test_the_workflow_watches_both_daily_runs_by_their_names_and_skips_successes():
    text = WORKFLOW.read_text(encoding='utf-8')
    for file, name in dn.WORKFLOWS.items():
        own = (ROOT / '.github' / 'workflows' / file).read_text(encoding='utf-8')
        assert re.search(r'^name: (.+)$', own, re.M).group(1).strip() == name
        assert f'"{name}"' in text
    assert "github.event.workflow_run.conclusion != 'success'" in text
    assert f'--body-file {dn.ALERT_FILE}' in text and dn.TITLE in text
    assert 'workflow_dispatch:' in (ROOT / '.github' / 'workflows' / dn.DEPLOY_FILE).read_text(encoding='utf-8')
