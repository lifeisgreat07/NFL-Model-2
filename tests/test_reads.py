"""What a run read, kept so it can be replayed (Stage 116 item 17, src/core/reads.py).

Run with: pytest tests/test_reads.py -v
"""
import hashlib
import inspect
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from src.core import reads

ROOT = Path(__file__).resolve().parents[1]


def source(served):
    calls = []

    def get(url):
        calls.append(url)
        item = served[url]
        if isinstance(item, Exception):
            raise item
        return item.pop(0) if isinstance(item, list) else item
    return get, calls


def clock():
    return datetime(2026, 12, 13, 21, 0, tzinfo=UTC)


def test_without_a_folder_the_reader_is_untouched(monkeypatch):
    monkeypatch.delenv(reads.ENV, raising=False)
    get, _ = source({'u': b'x'})
    assert reads.record(get) is get, 'a local run or a test would write files'


def test_every_body_is_kept_once_under_its_fingerprint_with_a_line_per_read(tmp_path):
    get, _ = source({'a': b'alpha', 'b': b'alpha', 'c': b'gamma'})
    rec = reads.record(get, tmp_path, clock)
    assert [rec(u) for u in ('a', 'b', 'c')] == [b'alpha', b'alpha', b'gamma'], 'the run is handed something else'
    digest = hashlib.sha256(b'alpha').hexdigest()
    assert sorted(p.name for p in tmp_path.glob('*.bin')) == sorted([f'{digest}.bin',
                                                                      f'{hashlib.sha256(b"gamma").hexdigest()}.bin'])
    got = reads.lines(tmp_path)
    assert [(x['url'], x['sha256'], x['bytes'], x['at']) for x in got][:2] == [
        ('a', digest, 5, '2026-12-13T21:00:00Z'), ('b', digest, 5, '2026-12-13T21:00:00Z')]


def test_a_failed_read_is_noted_and_still_fails(tmp_path):
    get, _ = source({'down': OSError('403')})
    rec = reads.record(get, tmp_path, clock)
    with pytest.raises(OSError):
        rec('down')
    assert reads.lines(tmp_path) == [{'at': '2026-12-13T21:00:00Z', 'url': 'down', 'error': 'OSError'}]


def test_a_replay_serves_each_address_in_the_order_it_was_read(tmp_path):
    get, _ = source({'page': [b'first', b'second'], 'other': b'o', 'down': OSError('x')})
    rec = reads.record(get, tmp_path, clock)
    rec('page'), rec('page'), rec('other')
    with pytest.raises(OSError):
        rec('down')
    again = reads.replayer(tmp_path)
    assert [again('page'), again('page'), again('page'), again('other')] == [b'first', b'second', b'second', b'o']
    for url in ('never', 'down'):
        with pytest.raises(KeyError):
            again(url)


def test_a_changed_or_missing_body_fails_verification(tmp_path):
    get, _ = source({'a': b'alpha', 'b': b'beta'})
    rec = reads.record(get, tmp_path, clock)
    rec('a'), rec('b')
    assert reads.verify(tmp_path) == []
    a = hashlib.sha256(b'alpha').hexdigest()
    (tmp_path / f'{a}.bin').write_bytes(b'tampered')
    (tmp_path / f'{hashlib.sha256(b"beta").hexdigest()}.bin').unlink()
    assert len(reads.verify(tmp_path)) == 2
    assert reads.main(['verify', str(tmp_path)]) == 1


def test_the_fingerprints_are_appended_by_each_reads_month(tmp_path):
    run = tmp_path / 'run'
    run.mkdir()
    (run / reads.INDEX).write_text(
        '\n'.join(json.dumps(x) for x in ({'at': '2026-11-30T23:59:00Z', 'url': 'a', 'sha256': 'x', 'bytes': 1},
                                          {'at': '2026-12-01T00:01:00Z', 'url': 'b', 'sha256': 'y', 'bytes': 1})) + '\n',
        encoding='utf-8')
    data = tmp_path / 'data' / 'nhl'
    (data / 'reads').mkdir(parents=True)
    (data / 'reads' / '2026-12.jsonl').write_text('{"earlier": 1}\n', encoding='utf-8')
    assert reads.main(['commit', str(run), str(data)]) == 0
    assert [json.loads(x)['url'] for x in (data / 'reads' / '2026-11.jsonl').read_text(encoding='utf-8').splitlines()] == ['a']
    dec = (data / 'reads' / '2026-12.jsonl').read_text(encoding='utf-8').splitlines()
    assert json.loads(dec[0]) == {'earlier': 1} and json.loads(dec[1])['url'] == 'b', 'the month file was rewritten'
    assert reads.main(['commit', str(tmp_path / 'nothing'), str(data)]) == 0


@pytest.mark.parametrize('sport', ['nhl', 'nba'])
def test_each_daily_run_records_what_it_reads_and_keeps_it(sport):
    daily = __import__(f'src.sports.{sport}.daily', fromlist=['main'])
    main = inspect.getsource(daily.main)
    assert '    get = reads.record(get)\n' in main.split('\n', 3)[-1][:400], 'the reader is not wrapped first thing'
    wf = (ROOT / '.github' / 'workflows' / f'{sport}-daily.yml').read_text(encoding='utf-8')
    run = wf.index(f'python -m src.sports.{sport}.daily')
    assert f'READS_DIR: data/{sport}/reads/run' in wf[run - 300:run]
    commit = wf.index(f'python -m src.core.reads commit data/{sport}/reads/run data/{sport}')
    assert run < commit < wf.index(f'git add data/{sport}'), 'the fingerprints are not in the run\'s commit'
    assert f'name: {sport}-reads-${{{{ github.run_id }}}}' in wf and 'retention-days: 90' in wf
    assert 'data/*/reads/run/' in (ROOT / '.gitignore').read_text(encoding='utf-8'), 'the bodies would be committed'


def test_the_nhls_box_scores_are_recorded_too():
    from src.sports.nhl import daily
    assert 'refresh_season(season, sched, get=reads.record(history.fetch))' in inspect.getsource(daily.main)
