"""A day board's games and picks written in columns, so a page does not spell every field's name once a game.

The NBA's page holds 1,231 games and, by late December, 478 picks. As a list of objects each game repeats ten
names and each pick eighteen, and by 2026-12-28 the page stood 4 KB under its 800,000-byte budget
(tests/browser/check_page.py) with most of the season still to be played. In columns each name is written once,
and a column that repeats itself (a status, a book, a save time) keeps each value once and an index per row.

Nothing is rounded or dropped. `pack_board` changes only how the page's JSON block is written; the page's own
`unpackBoard` (src/core/day_board.js) turns it back into the same objects before anything reads them, and
`unpack_board` does the same here for the tests and the browser checks. A field a row does not have stays
missing, which is not the same as null: the board asks for both.

A packed value is {"$x": column}, with "$k" (the keys) for an object keyed by game id. A column is one of:

    [v, v, ...]                   the values as they are
    {"v": [...], "i": [...]}      each distinct value once and an index per row, -1 for a missing one
    {"n": rows, "c": {name: column}, "at": [...]}   objects, themselves in columns; "at" says which rows have one,
                                  when some do not, and "len" how many rows there are
"""
from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

#: The parts of a day board that grow with the season: the games, and what is kept per game id.
GROWING = ('games', 'picks', 'proof', 'shots')
MISSING: Any = object()


def _size(x: Any) -> int:
    return len(json.dumps(x, separators=(',', ':'), ensure_ascii=False))


def _column(values: Sequence[Any]) -> Any:
    at = [i for i, v in enumerate(values) if v is not MISSING]
    present = [values[i] for i in at]
    if present and all(isinstance(v, dict) for v in present):
        names = list(dict.fromkeys(k for v in present for k in v))
        out: dict[str, Any] = {'n': len(present), 'c': {k: _column([v.get(k, MISSING) for v in present]) for k in names}}
        if len(at) < len(values):
            out |= {'at': at, 'len': len(values)}
        return out
    seen: dict[str, int] = {}
    distinct: list[Any] = []
    index = []
    for v in values:
        if v is MISSING:
            index.append(-1)
            continue
        key = json.dumps(v, sort_keys=True)  # 1, 1.0 and True are different values here
        if key not in seen:
            seen[key] = len(distinct)
            distinct.append(v)
        index.append(seen[key])
    once = {'v': distinct, 'i': index}
    plain = list(values)
    return plain if len(at) == len(values) and _size(plain) <= _size(once) else once


def _values(column: Any) -> list[Any]:
    if isinstance(column, list):
        return column
    if 'i' in column:
        return [MISSING if i < 0 else json.loads(json.dumps(column['v'][i])) for i in column['i']]
    rows: list[Any] = [{} for _ in range(column['n'])]
    for name, col in column['c'].items():
        for row, v in zip(rows, _values(col), strict=True):
            if v is not MISSING:
                row[name] = v
    if 'at' not in column:
        return rows
    out: list[Any] = [MISSING] * column['len']
    for i, row in zip(column['at'], rows, strict=True):
        out[i] = row
    return out


def pack_board(board: Mapping[str, Any]) -> dict[str, Any]:
    """The board with its growing parts in columns; everything else as it is."""
    out = dict(board)
    for part in GROWING:
        v = board.get(part)
        if isinstance(v, list) and v:
            out[part] = {'$x': _column(v)}
        elif isinstance(v, dict) and v:
            out[part] = {'$k': list(v), '$x': _column(list(v.values()))}
    return out


def unpack_board(board: Mapping[str, Any]) -> dict[str, Any]:
    """The board as it was before `pack_board`; a part that is not packed is left as it is."""
    out = dict(board)
    for part in GROWING:
        v = board.get(part)
        if isinstance(v, dict) and '$x' in v:
            values = _values(v['$x'])
            out[part] = dict(zip(v['$k'], values, strict=True)) if '$k' in v else values
    return out
