"""What the agents' work takes (Stage 122 item 80): src/sports/nfl/recent_runs.py agent_time and the Checking
page's table (src/dashboard/app_pages.js agentTimeHtml).

Run with: pytest tests/test_agent_time.py -v
"""
from __future__ import annotations

import json
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from src.sports.nfl import recent_runs as rr
from tests.optional import require_tool

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'src' / 'dashboard' / 'app_pages.js').read_text(encoding='utf-8').replace('\r\n', '\n')


def run(minutes, status='completed', conclusion='success'):
    return {'status': status, 'conclusion': conclusion, 'run_started_at': '2026-12-14T10:00:00Z',
            'updated_at': f'2026-12-14T10:{minutes:02d}:00Z', 'html_url': 'https://github.com/x'}


def getter(by_file):
    def get(url, token=None):
        for file, runs in by_file.items():
            if f'/workflows/{file}/' in url:
                if runs is None:
                    raise OSError('refused')
                return {'workflow_runs': runs}
        return {'workflow_runs': []}
    return get


def test_each_agent_gets_its_finished_runs_median_and_total():
    got = rr.agent_time('o/r', get=getter({'booth-pr-audit.yml': [run(20), run(30), run(10), run(5, 'in_progress'), run(1, conclusion='failure')],
                                            'scout-preflight.yml': [run(2), run(4)]}))
    assert got['Booth'] == {'runs': 3, 'median_minutes': 20.0, 'total_minutes': 60.0}
    assert got['Scout'] == {'runs': 2, 'median_minutes': 3.0, 'total_minutes': 6.0}
    assert 'Spotter' not in got


def test_an_agent_that_cannot_be_read_is_left_out_and_the_rest_still_are():
    got = rr.agent_time('o/r', get=getter({'booth-pr-audit.yml': None, 'spotter.yml': [run(7)]}))
    assert list(got) == ['Spotter']


def test_the_runs_file_carries_the_agents(tmp_path, monkeypatch):
    monkeypatch.setattr(rr, 'fetch_all', lambda *a, **k: {})
    out = tmp_path / 'recent_runs.json'
    rr.main(['--repo', 'o/r', '--out', str(out)], get=getter({'line-judge-diagnose.yml': [run(3)]}),
            now=datetime(2026, 12, 14, tzinfo=UTC))
    assert json.loads(out.read_text(encoding='utf-8'))['agents'] == {
        'Line Judge': {'runs': 1, 'median_minutes': 3.0, 'total_minutes': 3.0}}


def table(times):
    esc = (ROOT / 'src' / 'core' / 'escape.js').read_text(encoding='utf-8')
    fn = re.search(r'^function agentTimeHtml\(times\)\{.*?\n\}\n', APP, re.S | re.M).group(0)
    r = subprocess.run([require_tool('node'), '-e', esc + fn + f'console.log(JSON.stringify(agentTimeHtml({json.dumps(times)})));'],
                       capture_output=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_the_table_gives_each_agent_and_says_why_time_is_the_cost():
    html = table({'Booth': {'runs': 3, 'median_minutes': 20, 'total_minutes': 60.4}})
    assert '<th scope="row">Booth</th><td class="num">3</td><td class="num">20.0</td><td class="num">60</td>' in html
    assert 'a run has no price of its own' in html


@pytest.mark.parametrize('times', [None, {}])
def test_nothing_read_nothing_shown(times):
    assert table(times) == ''


def test_the_checking_page_draws_it():
    assert '${agentTimeHtml(recentRuns && recentRuns.agents)}`;' in APP
