"""A day board's games and picks travel in columns and arrive as the same objects (src/core/columns.py).

Run with: pytest tests/test_columns.py -v
"""
from __future__ import annotations

import json
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from src.core import columns
from src.sports.nba import site as nba
from src.sports.nhl import site as nhl
from tests.optional import require_tool

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 28, 12, tzinfo=UTC)
DAY_BOARD = (ROOT / 'src' / 'core' / 'day_board.js').read_text(encoding='utf-8').replace('\r\n', '\n')

#: Every shape a row can take: a field that is null, one that is missing, values that differ only by type, a nested
#: object some rows do not have, a list, and a column of lists and nulls.
AWKWARD = {
    'games': [{'id': str(i), 'hs': None if i % 2 else i, 'tv': i % 3 == 0, 'status': 'final'} for i in range(7)],
    'picks': {
        '1': {'a': 0.5, 'n': 1, 'why': None, 'market': {'hp': 102.0, 'book': 'X'}, 'out': ['A', 'B'], 'parts': None},
        '2': {'a': 0.25, 'n': 1.0, 'out': [], 'parts': {'base': 0.1}},
        '3': {'a': 0.5, 'n': True, 'market': {'hp': None}, 'out': ['A', 'B'], 'parts': None},
        '4': {},
    },
    'proof': {'1': 'abc', '2': 'abc', '3': None},
    'shots': {},
    'teams': {'BOS': {'name': 'Boston'}},
}


def in_the_page(board: dict) -> dict:
    """The board as the page's own unpackBoard gives it back."""
    fns = ''.join(re.search(rf'^function {n}\(.*?\n\}}\n', DAY_BOARD, re.S | re.M).group(0)
                  for n in ('columnValues', 'unpackBoard'))
    r = subprocess.run([require_tool('node'), '-e', fns + "let s = ''; process.stdin.on('data', d => { s += d; }).on('end', () => "
                        "process.stdout.write(JSON.stringify(unpackBoard(JSON.parse(s)))));"],
                       input=json.dumps(board), capture_output=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def exact(x: object) -> str:
    """Text that tells null from missing and 1 from true. A page's own JSON writes a whole float as 1 and minus zero as 0."""
    return re.sub(r'-0(?![.\d])', '0', re.sub(r'(\d)\.0\b', r'\1', json.dumps(x, sort_keys=True)))


def test_every_shape_of_row_comes_back_as_it_was() -> None:
    packed = json.loads(json.dumps(columns.pack_board(AWKWARD)))
    assert '$x' in packed['games'] and '$k' in packed['picks'] and packed['teams'] == AWKWARD['teams']
    assert json.dumps(columns.unpack_board(packed), sort_keys=True) == json.dumps(AWKWARD, sort_keys=True)
    assert exact(in_the_page(packed)) == exact(AWKWARD)


def test_two_rows_never_share_one_list() -> None:
    """A value kept once is copied for each row, so a page that sorts one pick's list does not sort another's."""
    packed = columns.pack_board({'picks': {str(i): {'out': ['a long enough name', 'another long name']} for i in range(4)}})
    assert packed['picks']['$x']['c']['out'].keys() == {'v', 'i'}
    picks = columns.unpack_board(packed)['picks']
    picks['0']['out'].append('changed')
    assert picks['1']['out'] == ['a long enough name', 'another long name']
    fns = ''.join(re.search(rf'^function {n}\(.*?\n\}}\n', DAY_BOARD, re.S | re.M).group(0) for n in ('columnValues', 'unpackBoard'))
    r = subprocess.run([require_tool('node'), '-e', fns + f'const p = unpackBoard({json.dumps(packed)}).picks; p["0"].out.push("changed");'
                        'console.log(p["1"].out.length)'], capture_output=True, encoding='utf-8')
    assert r.stdout.strip() == '2', r.stderr


def test_a_board_that_is_not_packed_is_left_alone() -> None:
    """The browser checks rewrite a built page's data as plain JSON."""
    assert columns.unpack_board(AWKWARD) == AWKWARD
    assert exact(in_the_page(AWKWARD)) == exact(AWKWARD)


@pytest.mark.parametrize('sport', ['nba', 'nhl'])
def test_the_real_page_carries_the_whole_season_in_columns(sport: str) -> None:
    if sport == 'nba':
        data = nba.payload(NOW)
        board, html = data['board'], nba.render(data)
    else:
        board = nhl.payload(2026, NOW)
        html = nhl.render(board)
    sent = json.loads(re.search(rf'<script id="{sport}-data" type="application/json">(.*?)</script>', html, re.S).group(1))
    sent = sent['board'] if sport == 'nba' else sent
    assert len(board['games']) > 1000
    assert '$x' in sent['games'], 'the games are written out in full again'
    want = json.loads(json.dumps(board))
    assert columns.unpack_board(sent) == want
    assert exact(in_the_page(sent)) == exact(want)
    def size(b: dict) -> int:
        return len(json.dumps({k: b.get(k) for k in columns.GROWING}, separators=(',', ':')))
    assert size(sent) < 0.6 * size(want), (size(sent), size(want))


def test_each_board_is_unpacked_before_anything_reads_it() -> None:
    js = {s: (ROOT / 'src' / 'sports' / s / 'pages' / f'{s}.js').read_text(encoding='utf-8') for s in ('nba', 'nhl')}
    assert 'const BD = unpackBoard(DATA.board);\n' in js['nba'].replace('\r\n', '\n')
    assert "const DATA = unpackBoard(JSON.parse(document.getElementById('nhl-data').textContent));\n" in js['nhl'].replace('\r\n', '\n')
