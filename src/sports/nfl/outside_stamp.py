"""A timestamp for each locked week of picks, outside GitHub (Stage 119 item 64).

The lock proof already shows the commit that saved a week's picks and when GitHub says it was pushed.
That is GitHub's word. This adds a witness GitHub does not control: right after the run that locks a
week writes predictions/nfl/<season>_week<N>.json, the file's SHA-256 goes to two public OpenTimestamps
calendars, and their replies are kept as a standard proof file,
data/nfl/stamps/<season>_week<N>.json.ots. Each calendar commits the digest into Bitcoin's block chain
within hours, so anyone can later show the file existed, byte for byte, before that block, with the
OpenTimestamps client (`ots upgrade`, then `ots verify -f <picks file> <proof>`), and with no trust in
this project or in GitHub. docs/operations.md says how.

Only the digest leaves the runner; the file itself is public already. A proof is written once and
never rewritten. If neither calendar answers, the week has no proof and the run says so: a timestamp is
evidence about a pick, never a reason to lose one, so the workflow step cannot fail the run.

    python -m src.sports.nfl.outside_stamp --new       (stamp each locked week this run created)
"""
from __future__ import annotations

import argparse
import hashlib
import subprocess
import urllib.request
from collections.abc import Callable, Sequence
from pathlib import Path

from src.sports.nfl.paths import DATA_DIR, ROOT, parse_week

#: The OpenTimestamps proof file's header, then its version (1) and the file hash it holds (SHA-256).
MAGIC = b'\x00OpenTimestamps\x00\x00Proof\x00\xbf\x89\xe2\xe8\x84\xe8\x92\x94'
VERSION_AND_SHA256 = b'\x01\x08'
#: Where one calendar's reply ends and the next begins.
FORK = b'\xff'
CALENDARS = ('https://a.pool.opentimestamps.org', 'https://b.pool.opentimestamps.org')
STAMP_DIR = DATA_DIR / 'stamps'

Post = Callable[[str, bytes], bytes]


def _post(url: str, digest: bytes) -> bytes:
    req = urllib.request.Request(f'{url}/digest', data=digest, method='POST',
                                 headers={'Accept': 'application/vnd.opentimestamps.v1', 'User-Agent': 'sportalytics'})
    with urllib.request.urlopen(req, timeout=20) as r:
        return bytes(r.read())


def proof(digest: bytes, replies: Sequence[bytes]) -> bytes:
    """A detached proof file for `digest` holding every calendar's reply, one branch each."""
    if len(digest) != 32 or not replies:
        raise ValueError('a proof needs a SHA-256 digest and at least one calendar reply')
    return MAGIC + VERSION_AND_SHA256 + digest + b''.join(FORK + r for r in replies[:-1]) + replies[-1]


def stamp(path: Path, post: Post = _post, out_dir: Path | None = None) -> Path | None:
    """Stamp one file; the proof's path, or None when no calendar answered or a proof already exists."""
    out = (STAMP_DIR if out_dir is None else out_dir) / f'{path.name}.ots'
    if out.exists():
        print(f'{out.name}: already stamped, left alone')
        return None
    digest = hashlib.sha256(path.read_bytes()).digest()
    replies = []
    for url in CALENDARS:
        try:
            reply = post(url, digest)
        except (OSError, ValueError) as exc:
            print(f'{path.name}: {url} did not answer: {exc}')
            continue
        if reply:
            replies.append(reply)
    if not replies:
        print(f'{path.name}: no calendar answered, so this week has no outside timestamp')
        return None
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(proof(digest, replies))
    print(f'{path.name}: SHA-256 {digest.hex()} stamped by {len(replies)} calendar(s), proof in {out}')
    return out


def new_locks(root: Path = ROOT, run: Callable[..., str] | None = None) -> list[Path]:
    """The locked weeks this run created: picks files git does not know yet (a preview, a skipped week or a
    grade lives elsewhere and is never one)."""
    def _git(*args: str) -> str:
        return subprocess.run(['git', *args], cwd=root, capture_output=True, text=True, check=True).stdout
    out = (run or _git)('ls-files', '--others', '--exclude-standard', '--', 'predictions/nfl')
    return [root / p for p in out.split() if '/' not in p.removeprefix('predictions/nfl/')
            and p.endswith('.json') and parse_week(Path(p).stem) is not None]


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--new', action='store_true', help='stamp each locked week this run created')
    ap.add_argument('files', nargs='*', type=Path)
    args = ap.parse_args(argv)
    files = list(args.files) + (new_locks() if args.new else [])
    if not files:
        print('No newly locked week to stamp.')
    for f in files:
        stamp(f)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
