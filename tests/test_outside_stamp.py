"""A timestamp for each locked week of picks, outside GitHub (Stage 119 item 64).

src/sports/nfl/outside_stamp.py; the proof format is OpenTimestamps' detached
file: its header, version 1, the SHA-256 tag, the digest, then each calendar's
reply as a branch (a fork mark before every branch but the last). The format
was checked against the OpenTimestamps library on a real reply for week 14
(both calendars' attestations parsed); these tests hold the bytes to it.

Run with: pytest tests/test_outside_stamp.py -v
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from src.sports.nfl import outside_stamp as os_

ROOT = Path(__file__).resolve().parents[1]


def picks(tmp_path: Path, name: str = '2026_week15.json', body: bytes = b'[{"home": "KC"}]') -> Path:
    p = tmp_path / name
    p.write_bytes(body)
    return p


def test_the_proof_is_the_header_the_digest_and_each_reply_as_a_branch():
    d = hashlib.sha256(b'x').digest()
    assert os_.proof(d, [b'A', b'BB']) == os_.MAGIC + b'\x01\x08' + d + b'\xffA' + b'BB'
    assert os_.proof(d, [b'A']) == os_.MAGIC + b'\x01\x08' + d + b'A'
    assert os_.MAGIC == b'\x00OpenTimestamps\x00\x00Proof\x00\xbf\x89\xe2\xe8\x84\xe8\x92\x94'


@pytest.mark.parametrize('digest, replies', [(b'short', [b'A']), (b'\x00' * 32, [])])
def test_a_proof_needs_a_full_digest_and_a_reply(digest, replies):
    with pytest.raises(ValueError):
        os_.proof(digest, replies)


def test_both_calendars_get_the_files_digest_and_the_proof_is_written(tmp_path):
    f = picks(tmp_path)
    sent = []
    out = os_.stamp(f, lambda url, d: sent.append((url, d)) or url[-1].encode(), tmp_path / 'stamps')
    digest = hashlib.sha256(f.read_bytes()).digest()
    assert [u for u, _ in sent] == list(os_.CALENDARS) and all(d == digest for _, d in sent)
    assert out == tmp_path / 'stamps' / '2026_week15.json.ots'
    assert out.read_bytes() == os_.proof(digest, [b'g', b'g'])


def test_one_calendar_down_still_stamps_and_none_up_writes_nothing(tmp_path):
    f = picks(tmp_path)

    def half(url, d):
        if 'a.pool' in url:
            raise OSError('refused')
        return b'R'
    assert os_.stamp(f, half, tmp_path / 's').read_bytes().endswith(b'R')

    def down(url, d):
        raise OSError('refused')
    assert os_.stamp(picks(tmp_path, '2026_week16.json'), down, tmp_path / 's') is None
    assert not (tmp_path / 's' / '2026_week16.json.ots').exists()


def test_a_proof_is_never_rewritten(tmp_path):
    f = picks(tmp_path)
    first = os_.stamp(f, lambda u, d: b'1', tmp_path / 's').read_bytes()
    f.write_bytes(b'changed')
    assert os_.stamp(f, lambda u, d: b'2', tmp_path / 's') is None
    assert (tmp_path / 's' / '2026_week15.json.ots').read_bytes() == first


def test_only_newly_written_locked_weeks_are_stamped(tmp_path):
    listed = ('predictions/nfl/2026_week15.json\npredictions/nfl/preview/2026_week16.json\n'
              'predictions/nfl/skipped/2026_week9.json\npredictions/nfl/2026_week15_lines.json\n')
    got = os_.new_locks(tmp_path, run=lambda *a: listed)
    assert got == [tmp_path / 'predictions/nfl/2026_week15.json']


def test_the_weekly_run_stamps_right_after_the_lock_and_cannot_fail_for_it():
    wf = (ROOT / '.github' / 'workflows' / 'nfl-weekly-update.yml').read_text(encoding='utf-8')
    step = wf[wf.index('- name: Timestamp the locked week outside GitHub'):]
    step = step[:step.index('- name:', 10)]
    assert 'continue-on-error: true' in step and 'python -m src.sports.nfl.outside_stamp --new' in step
    assert wf.index('- name: Generate/lock in this week') < wf.index('- name: Timestamp the locked week') \
        < wf.index('- name: Commit and push changes')
