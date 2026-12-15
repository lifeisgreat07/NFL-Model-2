"""The Operations page (Stage 116 items 25, 16 and 28; Mark chose option A, the status board, on 2026-12-13).

What the build reads (src/site/ops.py: each sport's dates; src/core/incidents.py: the last 90 days of alerts;
src/sports/nfl/recent_runs.py: each job's last 14 runs), how the browser turns the dates into fresh, late, stale or
quiet against the visitor's clock (src/site/ops/ops.js), and that the site build puts the page at ops/ without letting
its failure cost any other page.

Run with: pytest tests/test_ops_page.py -v
"""
import json
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from src.core import incidents
from src.site import build, ops
from src.sports.nfl import recent_runs
from tests.js_source import function_source
from tests.optional import require_tool

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'src' / 'site' / 'ops' / 'ops.js').read_text(encoding='utf-8')
NODE = shutil.which('node')
NOW = datetime(2026, 12, 13, 22, 0, tzinfo=UTC)
KEY = '<!-- alert-key: 0123456789abcdef -->'


def write(path: Path, doc: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc), encoding='utf-8')


# --- incidents --------------------------------------------------------------------------------

def issue(n, created, closed=None, body=KEY, pr=False):
    out = {'number': n, 'title': f'alert {n}', 'created_at': created, 'closed_at': closed, 'body': body,
           'html_url': f'https://example/{n}'}
    if pr:
        out['pull_request'] = {}
    return out


def test_only_issues_an_alert_opened_are_incidents():
    assert incidents.entry(issue(1, '2026-12-01T00:00:00Z'))['number'] == 1
    assert incidents.entry(issue(2, '2026-12-01T00:00:00Z', body='a person wrote this')) is None
    assert incidents.entry(issue(3, '2026-12-01T00:00:00Z', pr=True)) is None


def test_the_log_stops_at_ninety_days_and_keeps_open_and_closed_alerts():
    pages = {1: [issue(9, '2026-12-13T01:00:00Z'), issue(8, '2026-12-10T01:00:00Z', '2026-12-10T09:00:00Z'),
                 issue(7, '2026-09-13T21:00:00Z'), issue(6, '2026-09-01T00:00:00Z')]}
    seen = []

    def get(url, token):
        seen.append(url)
        return pages[int(url.rsplit('page=', 1)[1])]
    got = incidents.fetch('o/r', NOW, None, get)
    assert [a['number'] for a in got] == [9, 8], 'an alert older than 90 days is listed, or a newer one is missing'
    assert got[1]['closed_utc'] == '2026-12-10T09:00:00Z' and got[0]['closed_utc'] is None
    assert len(seen) == 1, 'it read past the first page though that page already reached 90 days back'


def test_a_failed_read_writes_nothing_and_does_not_fail_the_build(tmp_path):
    def broken(url, token):
        raise OSError('no network')
    out = tmp_path / 'incidents.json'
    assert incidents.main(['--repo', 'o/r', '--out', str(out)], get=broken, now=NOW) == 0
    assert not out.exists()


# --- runs per job -----------------------------------------------------------------------------

def test_each_job_keeps_its_last_fourteen_runs_newest_first(tmp_path):
    def get(url, token):
        n = 20 if 'nhl-daily' in url else 2
        return {'workflow_runs': [{'status': 'completed', 'conclusion': 'success', 'event': 'schedule',
                                   'run_started_at': f'2026-12-{1 + i:02d}T10:00:00Z', 'html_url': f'u{i}'}
                                  for i in range(n)]}
    out = tmp_path / 'rr.json'
    assert recent_runs.main(['--repo', 'o/r', '--out', str(out)], get=get, now=NOW) == 0
    doc = json.loads(out.read_text(encoding='utf-8'))
    nhl = doc['by_workflow']['NHL daily run']
    assert len(nhl) == recent_runs.PER_WORKFLOW == 14
    assert nhl[0]['started_utc'] == '2026-12-20T10:00:00Z' and nhl[-1]['started_utc'] == '2026-12-07T10:00:00Z'
    assert len(doc['runs']) == recent_runs.SHOWN, 'the 30 newest runs across every job, for Checking the AI\'s work'


# --- what the build hands the page ------------------------------------------------------------

def test_a_day_sports_dates_come_from_its_own_files(tmp_path):
    write(tmp_path / 'results/nhl/schedule_2026.json', {'as_of': '2026-12-13', 'games': [
        {'start_utc': '2026-12-13T00:00:00Z'}, {'start_utc': '2026-12-14T00:30:00Z'}, {'start_utc': None}]})
    write(tmp_path / 'results/nhl/forward_2026.json', {'through': '2026-12-12'})
    write(tmp_path / 'predictions/nhl/2026/1.json', {'saved_utc': '2026-12-13T14:01:00Z'})
    write(tmp_path / 'predictions/nhl/2026/2.json', {'saved_utc': '2026-12-13T21:01:00Z'})
    got = ops.day_sport('nhl', tmp_path, NOW)
    assert got == {'built': True, 'season': 2026, 'saved_utc': '2026-12-13T21:01:00Z', 'as_of': '2026-12-13',
                   'graded_through': '2026-12-12', 'last_game_utc': '2026-12-13T00:00:00Z',
                   'next_game_utc': '2026-12-14T00:30:00Z'}
    assert ops.day_sport('nba', tmp_path, NOW) == {'built': False}


def test_the_nfls_dates_are_its_newest_locked_and_graded_weeks(tmp_path):
    for w in (9, 13, 14):
        write(tmp_path / f'predictions/nfl/2026_week{w}.json',
              [{'gameday': '2026-12-10', 'gametime_et': '20:15'}, {'gameday': '2026-12-14', 'gametime_et': '20:15'}])
    write(tmp_path / 'results/nfl/2026_week13_graded.json', [])
    got = ops.nfl(tmp_path)
    assert got['locked_week'] == 14 and got['graded_week'] == 13, 'weeks compared as text: 9 would beat 14'
    assert (got['first_kickoff_utc'], got['last_kickoff_utc']) == ('2026-12-11T01:15:00Z', '2026-12-15T01:15:00Z')


def test_a_runs_file_without_the_per_job_history_is_not_read(tmp_path):
    old = tmp_path / 'rr.json'
    write(old, {'read_utc': 'x', 'runs': []})
    assert ops.facts(tmp_path, NOW, runs=old, incidents=tmp_path / 'none.json')['runs'] is None
    assert ops.facts(tmp_path, NOW, runs=old, incidents=tmp_path / 'none.json')['incidents'] is None


def test_the_page_is_whole_and_hashed_for_the_content_security_policy():
    html = ops.render(ops.facts(ROOT, NOW, runs=Path('none'), incidents=Path('none')))
    assert not build.unfilled(html)
    assert "script-src 'sha256-" in html, 'the inline scripts are not hashed into the policy'


# --- the visitor's clock ----------------------------------------------------------------------

def state(fn, fact, now):
    require_tool('node')
    src = ''.join(function_source(JS, f) for f in ('easternToday', 'daysBehind', fn))
    code = (f'const NOW = Date.parse({json.dumps(now)}); const HOUR = 3600000; const DAY = 24 * HOUR;\n{src}\n'
            f'console.log(JSON.stringify({fn}({json.dumps(fact)})));')
    r = subprocess.run([NODE, '-e', code], capture_output=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)[0]


DAY_FACT = {'as_of': '2026-12-13', 'last_game_utc': '2026-12-13T03:00:00Z', 'next_game_utc': '2026-12-14T00:00:00Z'}


@pytest.mark.parametrize('now, want', [('2026-12-13T22:00:00Z', 'ok'), ('2026-12-14T22:00:00Z', 'ok'),
                                       ('2026-12-15T22:00:00Z', 'late'), ('2026-12-16T22:00:00Z', 'bad')])
def test_a_day_sport_goes_late_then_stale_as_its_schedule_ages_on_the_visitors_clock(now, want):
    fact = dict(DAY_FACT, next_game_utc='2026-12-20T00:00:00Z') if now > '2026-12-14' else DAY_FACT
    fact = dict(fact, last_game_utc=now[:10] + 'T01:00:00Z')
    assert state('daySportState', fact, now) == want


def test_a_day_sport_with_no_games_either_side_is_quiet_not_stale():
    fact = {'as_of': '2026-07-01', 'last_game_utc': '2026-06-20T00:00:00Z', 'next_game_utc': '2026-10-01T00:00:00Z'}
    assert state('daySportState', fact, '2026-07-15T12:00:00Z') == 'quiet'


@pytest.mark.parametrize('now, want', [('2026-12-12T12:00:00Z', 'ok'), ('2026-12-26T12:00:00Z', 'bad'),
                                       ('2027-03-01T12:00:00Z', 'quiet')])
def test_the_nfl_is_stale_when_no_week_has_locked_for_nine_days_after_its_last_kickoff(now, want):
    fact = {'locked_week': 14, 'graded_week': 13, 'last_kickoff_utc': '2026-12-15T01:15:00Z'}
    assert state('nflState', fact, now) == want


def test_the_nfl_is_late_when_grading_falls_two_weeks_behind():
    fact = {'locked_week': 14, 'graded_week': 12, 'last_kickoff_utc': '2026-12-15T01:15:00Z'}
    assert state('nflState', fact, '2026-12-19T12:00:00Z') == 'late'


# --- the site build ---------------------------------------------------------------------------

def test_the_build_puts_the_page_at_ops_and_its_failure_costs_only_it(tmp_path):
    def ok(cmd):
        out = Path(cmd[cmd.index('--out') + 1])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text('<html>page</html>', encoding='utf-8')
        return 0
    assert build.build_ops(tmp_path, ok).built and (tmp_path / 'ops' / 'index.html').exists()
    failed = build.build_ops(tmp_path, lambda cmd: 1)
    assert not failed.published and 'exited 1' in failed.error and not (tmp_path / 'ops').exists()


def test_the_deploy_reads_the_alerts_before_it_builds():
    wf = (ROOT / '.github' / 'workflows' / 'deploy-pages.yml').read_text(encoding='utf-8')
    assert wf.index('src.core.incidents') < wf.index('src.site.build --out')
    assert 'data/incidents.json' in (ROOT / '.gitignore').read_text(encoding='utf-8'), 'the alerts would be committed'


def test_the_home_page_links_to_it():
    assert '<a href="ops/">Operations</a>' in (ROOT / 'src' / 'site' / 'home' / 'page.html').read_text(encoding='utf-8')
