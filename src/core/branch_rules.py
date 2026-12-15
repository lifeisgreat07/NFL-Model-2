"""main's branch rules, checked every night (Stage 118 item 47).

Every pick is trusted because it was committed to `main` before its game and never rewritten (src/core/picks_only_grow.py
refuses a commit that would rewrite one). A force-push to `main`, or deleting and recreating it, would rewrite that
history in one step, around every check. GitHub can refuse both with a ruleset on the branch: "Block force pushes"
(`non_fast_forward`) and "Restrict deletions" (`deletion`). Neither gets in the way of the runs, which only ever add
commits.

Rules that require reviews or status checks are not asked for here: the daily runs push their picks straight to
`main` with the runner's token, and such a rule would stop them.

GitHub answers "which rules apply to this branch" without credentials (`GET /repos/{repo}/rules/branches/main`), so
the nightly dependency audit reads it and raises "main can be rewritten" when either rule is missing, and closes that
alert when both are back.

    python -m src.core.branch_rules --repo OWNER/NAME --report branch-rules.md   (exit 1: a rule is missing)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

REQUIRED = {'non_fast_forward': 'Block force pushes', 'deletion': 'Restrict deletions'}
API = 'https://api.github.com'

Getter = Callable[[str], Any]


def _get(url: str) -> Any:
    req = urllib.request.Request(url, headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'branch-rules'})
    token = os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN')
    if token:
        req.add_header('Authorization', f'Bearer {token}')
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.load(resp)


def missing(repo: str, get: Getter = _get, branch: str = 'main') -> list[str]:
    """The required rules no ruleset applies to the branch, by the names GitHub's settings page uses."""
    present = {r.get('type') for r in get(f'{API}/repos/{repo}/rules/branches/{branch}')}
    return [label for rule, label in REQUIRED.items() if rule not in present]


def report(gaps: list[str]) -> str:
    return ('`main` can be rewritten: no ruleset on it turns on ' + ' or '.join(f'"{g}"' for g in gaps) + '. A '
            'force-push or a deletion of `main` would replace the saved picks\' history in one step. Add a branch '
            'ruleset for `main` with "Restrict deletions" and "Block force pushes" on, and nothing else '
            '(src/core/branch_rules.py says why nothing else).')


def main(argv: list[str] | None = None, get: Getter = _get) -> int:
    ap = argparse.ArgumentParser(description="Check main's branch rules")
    ap.add_argument('--repo', required=True)
    ap.add_argument('--report', required=True)
    args = ap.parse_args(argv)
    gaps = missing(args.repo, get)
    if gaps:
        Path(args.report).write_text(report(gaps) + '\n', encoding='utf-8')
        print(f'missing: {gaps}')
        return 1
    print('main refuses force pushes and deletion')
    return 0


if __name__ == '__main__':
    sys.exit(main())
