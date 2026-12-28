"""The handoff's derived half, written by the machine (Stage 122 item 79): src/agents/session_start.py
`--handoff`, and the worktree section it adds.

Run with: pytest tests/test_session_handoff.py -v
"""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from src.agents import session_start as ss

PORCELAIN = """worktree E:/repo
HEAD aaaaaaaa11111111
branch refs/heads/main

worktree E:/wt/s1
HEAD bbbbbbbb22222222
branch refs/heads/s1-thing

worktree E:/wt/s2
HEAD cccccccc33333333
branch refs/heads/s2-other

worktree E:/wt/old
HEAD dddddddd44444444
detached
"""


def fake_git(*args: str) -> str:
    if args[:2] == ('rev-list', '--count'):
        return {'origin/main..bbbbbbbb22222222': '3', 'origin/main..cccccccc33333333': '1'}.get(args[2], '0')
    if args[:3] == ('rev-parse', '--verify', '-q'):
        return {'origin/s1-thing': 'bbbbbbbb22222222', 'origin/s2-other': 'eeee'}.get(args[3], '')
    return ''


def test_the_porcelain_list_reads_as_one_record_per_worktree():
    trees = ss.parse_worktrees(PORCELAIN)
    assert [t['worktree'] for t in trees] == ['E:/repo', 'E:/wt/s1', 'E:/wt/s2', 'E:/wt/old']
    assert trees[3]['HEAD'] == 'dddddddd44444444' and 'branch' not in trees[3]


def test_each_worktree_says_its_branch_how_far_ahead_and_whether_origin_has_it():
    lines = ss.worktree_lines(ss.parse_worktrees(PORCELAIN), fake_git)
    assert lines == ['  E:/wt/s1  s1-thing bbbbbbbb  3 commit(s) not on main, pushed',
                     '  E:/wt/s2  s2-other cccccccc  1 commit(s) not on main, NOT pushed',
                     '  E:/wt/old  (detached) dddddddd  0 commit(s) not on main, detached']


def test_the_handoff_is_appended_dated_and_holds_the_derived_state(tmp_path, monkeypatch):
    path = tmp_path / 'NEXT.md'
    path.write_text('# earlier notes\n', encoding='utf-8')
    for name, line in (('repo_state', 'REPO'), ('branches', 'BRANCHES'), ('worktrees', 'TREES')):
        monkeypatch.setattr(ss, name, lambda line=line: print(line))
    called = []
    text = ss.append_handoff(path, offline=False, now=datetime(2026, 12, 14, 23, 5, tzinfo=UTC),
                             github=lambda: called.append(1) or print('GITHUB'))
    on_disk = path.read_text(encoding='utf-8')
    assert on_disk.startswith('# earlier notes\n') and on_disk.endswith(text)
    assert '## Derived state, 2026-12-14 23:05 UTC' in text
    assert all(w in text for w in ('REPO', 'BRANCHES', 'TREES', 'GITHUB')) and called == [1]


def test_offline_leaves_github_out(tmp_path, monkeypatch):
    for name in ('repo_state', 'branches', 'worktrees'):
        monkeypatch.setattr(ss, name, lambda: print('X'))
    text = ss.append_handoff(tmp_path / 'n.md', offline=True, github=lambda: print('GITHUB'))
    assert 'GITHUB' not in text


def test_session_start_lists_the_worktrees_and_takes_handoff():
    src = Path(ss.__file__).read_text(encoding='utf-8')
    body = src[src.index('def main('):]
    assert 'worktrees()' in body and 'append_handoff(args.handoff' in body
