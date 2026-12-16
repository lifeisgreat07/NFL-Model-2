"""main's branch rules (Stage 118 item 47, src/core/branch_rules.py).

Run with: pytest tests/test_branch_rules.py -v
"""
from pathlib import Path

import pytest

from src.core import branch_rules

ROOT = Path(__file__).resolve().parents[1]


def rules(*types):
    def get(url):
        assert url == 'https://api.github.com/repos/o/r/rules/branches/main'
        return [{'type': t, 'ruleset_id': 1} for t in types]
    return get


def test_both_rules_present_passes(tmp_path):
    report = tmp_path / 'r.md'
    assert branch_rules.main(['--repo', 'o/r', '--report', str(report)], rules('deletion', 'non_fast_forward', 'creation')) == 0
    assert not report.exists()


@pytest.mark.parametrize('types, gaps', [((), ['Block force pushes', 'Restrict deletions']),
                                         (('deletion',), ['Block force pushes']),
                                         (('non_fast_forward', 'pull_request'), ['Restrict deletions'])])
def test_a_missing_rule_fails_and_says_which(tmp_path, types, gaps):
    assert branch_rules.missing('o/r', rules(*types)) == gaps
    report = tmp_path / 'r.md'
    assert branch_rules.main(['--repo', 'o/r', '--report', str(report)], rules(*types)) == 1
    text = report.read_text(encoding='utf-8')
    assert all(f'"{g}"' in text for g in gaps) and 'and nothing else' in text


def test_the_nightly_audit_raises_and_closes_the_alert():
    wf = (ROOT / '.github' / 'workflows' / 'nightly-dependency-audit.yml').read_text(encoding='utf-8')
    step = wf[wf.index('- name: Check that main cannot be rewritten'):wf.index('- name: Close the alert if this run recovered')]
    assert 'python -m src.core.branch_rules' in step
    assert '--title "main can be rewritten" --body-file branch-rules.md' in step
    assert '--resolve --title "main can be rewritten"' in step
