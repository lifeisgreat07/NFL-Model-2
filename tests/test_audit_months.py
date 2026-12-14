"""Booth's reviews month by month (Stage 122 item 77): generate_dashboard.audit_months and the Checking page's
table (src/dashboard/app_pages.js auditMonthsHtml).

Run with: pytest tests/test_audit_months.py -v
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from src.sports.nfl import generate_dashboard as gd
from tests.optional import require_tool

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'src' / 'dashboard' / 'app_pages.js').read_text(encoding='utf-8').replace('\r\n', '\n')


def a(when, overall, claims=4, disc=0, unv=0, superseded=False, block=True):
    return {'posted_utc': when, 'overall': overall, 'claims': claims, 'discrepancies': disc, 'unverifiable': unv,
            'superseded': superseded, 'has_verdict_block': block}


AUDITS = [a('2026-11-02T10:00:00Z', 'SAFE TO MERGE', 5, 0, 1),
          a('2026-11-20T10:00:00Z', 'NEEDS HUMAN REVIEW', 6, 1, 2),
          a('2026-11-21T10:00:00Z', 'SAFE TO MERGE', 9, 9, 9, superseded=True),
          a('2026-12-01T10:00:00Z', 'DO NOT MERGE -- DISCREPANCIES FOUND', 3, 2, 0),
          a('2026-10-01T10:00:00Z', None, None, None, None, block=False)]


def test_each_month_counts_the_newest_review_of_each_change_with_a_verdict():
    got = gd.audit_months(AUDITS)
    assert [m['month'] for m in got] == ['2026-11', '2026-12']
    assert got[0] == {'month': '2026-11', 'reviews': 2, 'claims': 11, 'discrepancies': 1, 'unverifiable': 3,
                      'safe': 1, 'review': 1, 'do_not': 0}
    assert (got[1]['do_not'], got[1]['discrepancies']) == (1, 2)


def test_the_page_gets_the_months_beside_the_summary():
    page = gd.agent_log_for_page({'generated_utc': 'x', 'summary': {}, 'audits': AUDITS})
    assert page['months'] == gd.audit_months(AUDITS) and 'audits' not in page


def table(months):
    esc = (ROOT / 'src' / 'core' / 'escape.js').read_text(encoding='utf-8')
    const = re.search(r'^const AUDIT_MONTHS = .*?;\n', APP, re.M).group(0)
    fn = re.search(r'^function auditMonthsHtml\(months\)\{.*?\n\}\n', APP, re.S | re.M).group(0)
    r = subprocess.run([require_tool('node'), '-e', esc + const + fn + f'console.log(JSON.stringify(auditMonthsHtml({json.dumps(months)})));'],
                       capture_output=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_the_table_has_a_row_per_month_in_words():
    html = table(gd.audit_months(AUDITS))
    assert '<th scope="row">Nov 2026</th><td class="num">2</td><td class="num">11</td><td class="num">1</td>' in html
    assert '<th scope="row">Dec 2026</th>' in html and 'Sent to a person' in html


@pytest.mark.parametrize('months', [[], None])
def test_no_months_no_table(months):
    assert table(months) == ''


def test_the_checking_page_draws_it():
    assert '</div>${auditMonthsHtml(agentLog.months)}${agentsAtWork(agentLog.recent)}`;' in APP
