""""Checking the AI's work" -- the page that shows what the verifier caught.

Stage 3 built `src/agents/collect_agent_log.py` and tested it. Stage 7.5 was meant to
rebuild this page around its output. The gap nobody had noticed: THE COLLECTOR
HAD NEVER RUN. It was committed, covered by tests and mutations, and
`data/agent_log.json` did not exist -- nothing invoked it, and
`generate_dashboard.py` had never heard of it. A tested component wired to
nothing looks exactly like a working feature from inside the test suite.

So the tests here are mostly about the WIRING, which is what was missing:
a workflow that produces the file, a loader that reads it, an injection that
reaches the page, and a page that behaves correctly when the file is absent --
which is the state it ships in today and will stay in until the workflow runs.
"""

import json
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

from src.core.template_parts import JOINED_TEMPLATE
from src.sports.nfl import generate_dashboard as gd

TEMPLATE = JOINED_TEMPLATE
WORKFLOW = REPO_ROOT / '.github' / 'workflows' / 'collect-agent-log.yml'


def _page():
    return TEMPLATE.read_text(encoding='utf-8')


# ---------------------------------------------------------------------------
# The wiring that did not exist
# ---------------------------------------------------------------------------

def test_something_actually_runs_the_collector():
    """The defect this file exists for. `collect_agent_log.py` was committed,
    tested and mutation-covered, and nothing on earth invoked it."""
    assert WORKFLOW.exists(), (
        "no workflow runs src/agents/collect_agent_log.py, so data/agent_log.json is "
        "never produced and the page it feeds has nothing to render")
    text = WORKFLOW.read_text(encoding='utf-8')
    assert 'src/agents/collect_agent_log.py' in text
    assert 'data/agent_log.json' in text, "the workflow never commits its output"


def test_the_collector_workflow_is_not_a_pwn_request():
    """`pull_request_target` runs with the base repository's permissions and
    can be started from a fork. Combined with `contents: write` on a public
    repo that is the shape of the pwn-request vulnerability -- one careless
    "check out the PR head" away from running a stranger's code with a write
    token. The first draft of this workflow had exactly that, for no benefit:
    a push to main is the same signal without the exposure.

    Checked against the YAML with comment lines stripped: the workflow
    explains in a comment why it does not use pull_request_target, and the
    first version of this test failed on that explanation. Third time today a
    guard has matched inside a comment -- strip them before matching.
    """
    lines = [l for l in WORKFLOW.read_text(encoding='utf-8').splitlines()
             if not l.lstrip().startswith('#')]
    assert 'pull_request_target' not in '\n'.join(lines), (
        "collect-agent-log.yml uses pull_request_target while holding "
        "contents: write")


def _yaml(path=None):
    """The workflow with comment lines stripped (see the test above)."""
    return '\n'.join(l for l in (path or WORKFLOW).read_text(encoding='utf-8').splitlines()
                     if not l.lstrip().startswith('#'))


def test_the_collector_workflow_cannot_retrigger_itself():
    """It writes data/agent_log.json with a push to main. Since Stage 34
    item 28 push is not one of its triggers at all, so that commit cannot
    start it again whatever GitHub's token-push rule does. Until then a
    paths-ignore on its own output was the safeguard."""
    on = re.search(r'^on:\n(.*?)^\S', _yaml() + '\nend', re.S | re.M)
    assert on, 'the workflow has no on: block -- re-anchor this guard'
    assert not re.search(r'^\s+push:', on.group(1), re.M), (
        'the collector is triggered by a push again, and it writes with a push')


def test_the_collector_runs_when_a_pull_request_merges_and_only_then():
    """Stage 34 item 28 (Mark, 2026-09-29): one run per merged pull request,
    not one per push to main. A closed pull request that was not merged has
    no audit worth recording, and the job must say so, or every abandoned
    branch adds a bot commit."""
    text = _yaml()
    assert re.search(r'pull_request:\s*\n\s+types: \[closed\]', text), (
        'the collector no longer runs when a pull request closes')
    assert 'github.event.pull_request.merged == true' in text, (
        'the collector runs for pull requests closed without merging')
    assert 'workflow_dispatch:' in text, 'the manual catch-up run is gone'


def test_the_collector_checks_out_main_never_the_pull_request():
    """It holds contents: write and is started by a pull request event. Its
    checkout must be main: the merged state, never the pull request's head,
    which is where a stranger's code would come from."""
    text = _yaml()
    checkout = re.search(r'uses: actions/checkout@\S+.*?\n(\s+with:\n(?:\s{10}.*\n)+)', text + '\n')
    assert checkout, 'no checkout step found -- re-anchor this guard'
    assert re.search(r'^\s+ref: main$', checkout.group(1), re.M), checkout.group(1)
    assert 'pull_request.head' not in text


def test_the_generator_loads_and_injects_the_log():
    src = Path(gd.__file__).read_text(encoding='utf-8')
    assert 'def load_agent_log(' in src, "the generator cannot read the log"
    assert '__AGENT_LOG_JSON__' in src, "the generator never injects it"
    assert '__AGENT_LOG_JSON__' in _page(), "the template has no placeholder to fill"
    load = re.search(r'agent_log\s*=\s*load_agent_log\(\)', src)
    assert load, "main() never calls load_agent_log()"


def test_a_missing_log_is_none_and_not_an_empty_dict(tmp_path, monkeypatch):
    """`{}` was how the Team Deep-Dive page rendered empty for months: every
    caller treated it as real data and the page said nothing. Here the two
    states make opposite claims about the verifier -- "no audits recorded yet"
    versus "audits ran and found nothing" -- and the second is the flattering
    one. None forces the page to choose."""
    monkeypatch.setattr(gd, 'SHARED_DATA_DIR', tmp_path)
    assert gd.load_agent_log() is None


def test_a_present_log_is_read_back(tmp_path, monkeypatch):
    payload = {'summary': {'audits_total': 3}, 'audits': []}
    (tmp_path / 'agent_log.json').write_text(json.dumps(payload), encoding='utf-8')
    monkeypatch.setattr(gd, 'SHARED_DATA_DIR', tmp_path)
    assert gd.load_agent_log() == payload


# ---------------------------------------------------------------------------
# The page
# ---------------------------------------------------------------------------

def test_the_page_says_so_when_the_log_has_not_been_collected():
    """The state it ships in today. An empty scoreboard would read as "nothing
    was ever caught", which is the opposite of true."""
    page = _page()
    assert 'if(!agentLog || !agentLog.summary)' in page, (
        "renderAgentLog no longer distinguishes a missing log from a real one")
    assert 'has not been collected yet' in page, (
        "the missing-log branch renders nothing that tells the reader why")


def test_the_hand_written_incidents_survived_the_rebuild():
    """The incidents are the part a reader learns from, and the same mistake
    as the Roadmap was available here: replace a hand-written page with a
    live one and lose the writing.

    Incidents 2 and 3 moved in Stage 7 into the QB-leak case study -- both
    happened the afternoon that case study describes -- and the page carries
    a card linking to it. So the writing is checked where it now lives, not
    deleted from the check."""
    page = _page()
    for phrase in ('Incident 1', 'Case studies', 'data-case-study="qb-rating-leak"',
                   'The actual rule'):
        assert phrase in page, f"{phrase!r} was lost in the rebuild"
    doc = (REPO_ROOT / 'docs' / 'case-studies' / 'qb-rating-leak.md').read_text(encoding='utf-8')
    for phrase in ('Nothing in the repository could reproduce its numbers',  # was Incident 2
                   'had never checked anything'):                           # was Incident 3
        assert phrase in doc, f"the case study no longer carries {phrase!r}"


def test_the_page_is_named_in_plain_english_everywhere():
    """Two navigations plus the heading. A rename that misses one leaves the
    site calling the same page two different things."""
    page = _page()
    assert 'AI Reliability' not in page, (
        "the old jargon name survives somewhere -- check both navs and the h2")
    assert page.count('Checking the AI&#39;s work') >= 3, (
        "the plain-English name is missing from the heading or one of the navs")


def test_the_numbers_shown_are_the_ones_the_collector_produces():
    """The renderer reads summary keys by name. If the collector renames one,
    the page silently prints `undefined` rather than failing -- so the two
    lists are compared here instead."""
    page = _page()
    render = re.search(r'function renderAgentLog\(\)\{.*?\n\}', page, re.S)
    assert render, "renderAgentLog is gone"
    # \b: `recentRuns.agents` (Stage 122 item 80) ends in an s and is not the summary.
    used = set(re.findall(r'\bs\.([a-z_]+)', render.group(0)))
    assert len(used) >= 5, f'only {sorted(used)} read from the summary: the pattern has gone blind'
    produced = set(re.findall(r"'([a-z_]+)':", (REPO_ROOT / 'src' / 'agents' / 'collect_agent_log.py')
                              .read_text(encoding='utf-8').split('def summarise')[1]))
    missing = used - produced
    assert not missing, (
        f"the page reads summary fields the collector does not produce, so they "
        f"render as undefined: {sorted(missing)}")


def test_the_collector_pushes_its_commit_to_main():
    """On a pull_request run git-auto-commit-action pushes to github.head_ref
    unless told otherwise: the merged pull request's branch, already deleted.
    The first run after #232 (Stage 34 item 28) failed at exactly that step,
    so the commit step must name main."""
    text = _yaml()
    step = re.search(r'uses: stefanzweifel/git-auto-commit-action@[^\n]*\n\s+with:\n((?:\s{10}.*\n?)+)', text)
    assert step, 'no auto-commit step found -- re-anchor this guard'
    assert re.search(r'^\s+branch: main$', step.group(1), re.M), step.group(1)


if __name__ == '__main__':
    sys.exit(pytest.main([__file__, '-v']))
