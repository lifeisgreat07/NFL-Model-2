"""What a run read, kept so the run can be replayed (Stage 116 item 17).

A daily run reads the league's schedule and box scores, the starting goalies or the injury report, and the betting
lines, and a source can change what it serves for a past day. When a run's result is questioned, the question is
what it was given. This keeps the answer:

- `record(get, folder)` wraps a run's reader. Each body it returns is saved in `folder` under its SHA-256
  (`<sha256>.bin`, one copy however many times it is read), and one line per read goes to `folder/index.jsonl`: when,
  the address, the fingerprint and the size, or the error a failed read raised. The daily workflows set
  `READS_DIR` to `data/<sport>/reads/run/` (gitignored), upload it as an artifact (kept 90 days) and commit the index
  lines to
  `data/<sport>/reads/<YYYY-MM>.jsonl` (`commit_index`), so the fingerprints outlive the bodies.
- `replayer(folder)` is a reader that serves those bodies back, by address, in the order they were read, and refuses
  an address the run never read. `src.sports.nhl.daily.main(now=<the run's start>, get=replayer(folder))` re-does
  the run on exactly what it read (the NHL's box scores are read through `history.fetch`, so patch that too).
- `verify(folder)` checks every saved body against its fingerprint.

Without `READS_DIR` (a local run, a test) `record` returns the reader unchanged and nothing is written.
"""
from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

Get = Callable[[str], bytes]
INDEX = 'index.jsonl'
ENV = 'READS_DIR'


def _stamp(now: datetime | None = None) -> str:
    return (now or datetime.now(UTC)).strftime('%Y-%m-%dT%H:%M:%SZ')


def record(get: Get, folder: Path | str | None = None, clock: Callable[[], datetime] | None = None) -> Get:
    """`get`, keeping every body it returns in `folder` (by default `$READS_DIR`; unset, `get` itself)."""
    where = folder if folder is not None else os.environ.get(ENV)
    if not where:
        return get
    root = Path(where)
    root.mkdir(parents=True, exist_ok=True)

    def note(line: dict[str, object]) -> None:
        with (root / INDEX).open('a', encoding='utf-8') as fh:
            fh.write(json.dumps(line, sort_keys=True) + '\n')

    def recorded(url: str) -> bytes:
        at = _stamp(clock() if clock else None)
        try:
            body = get(url)
        except Exception as exc:
            note({'at': at, 'url': url, 'error': type(exc).__name__})
            raise
        digest = hashlib.sha256(body).hexdigest()
        path = root / f'{digest}.bin'
        if not path.exists():
            path.write_bytes(body)
        note({'at': at, 'url': url, 'sha256': digest, 'bytes': len(body)})
        return body
    return recorded


def lines(folder: Path) -> list[dict[str, object]]:
    path = Path(folder) / INDEX
    return [json.loads(x) for x in path.read_text(encoding='utf-8').splitlines() if x.strip()] if path.exists() else []


def replayer(folder: Path | str) -> Get:
    """A reader serving `folder`'s bodies back: each address's reads in the order they happened, the last one again
    once they run out. An address the run did not read, or read only with an error, raises KeyError."""
    root = Path(folder)
    queue: dict[str, list[str]] = {}
    for line in lines(root):
        if 'sha256' in line:
            queue.setdefault(str(line['url']), []).append(str(line['sha256']))
    served: dict[str, int] = {}

    def get(url: str) -> bytes:
        if url not in queue:
            raise KeyError(f'the recorded run did not read {url}')
        i = min(served.get(url, 0), len(queue[url]) - 1)
        served[url] = i + 1
        return (root / f'{queue[url][i]}.bin').read_bytes()
    return get


def verify(folder: Path | str) -> list[str]:
    """The fingerprints whose saved body is missing or no longer matches; empty when every read is intact."""
    root = Path(folder)
    bad = []
    for digest in sorted({str(x['sha256']) for x in lines(root) if 'sha256' in x}):
        path = root / f'{digest}.bin'
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            bad.append(digest)
    return bad


def commit_index(folder: Path | str, sport_data: Path | str) -> Path | None:
    """Append `folder`'s index lines to `sport_data/reads/<YYYY-MM>.jsonl`, by each read's own month. Returns the
    last file written, or None when nothing was read."""
    written = None
    for line in lines(Path(folder)):
        month = str(line['at'])[:7]
        out = Path(sport_data) / 'reads' / f'{month}.jsonl'
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open('a', encoding='utf-8') as fh:
            fh.write(json.dumps(line, sort_keys=True) + '\n')
        written = out
    return written


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Keep a run's fingerprints, or check a recorded run's bodies")
    sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('commit', help="append a recorded run's index lines to <data>/reads/<YYYY-MM>.jsonl")
    c.add_argument('folder')
    c.add_argument('data')
    v = sub.add_parser('verify', help='check every saved body against its fingerprint')
    v.add_argument('folder')
    args = ap.parse_args(argv)
    if args.cmd == 'commit':
        out = commit_index(args.folder, args.data)
        print(f'{len(lines(Path(args.folder)))} reads appended to {out}' if out else 'nothing was read')
        return 0
    bad = verify(args.folder)
    print('every body matches its fingerprint' if not bad else f'{len(bad)} bodies missing or changed: {bad}')
    return 1 if bad else 0


if __name__ == '__main__':
    raise SystemExit(main())
