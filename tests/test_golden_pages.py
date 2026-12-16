"""The NHL and NBA pages, rebuilt from a frozen week, are the golden pages (Stage 117 item 33).

A difference fails with where it is. If the change was meant, rewrite the
golden files and commit the diff with the reason:

    python -m tests.golden_pages --update

tests/golden_pages.py says what is frozen and why.
"""
from __future__ import annotations

import json
from typing import Any

import pytest

from tests import golden_pages as gp


def first_difference(got: Any, want: Any, path: str = '') -> str | None:
    """The first place two JSON values differ, as a path, or None."""
    if isinstance(got, dict) and isinstance(want, dict):
        for k in sorted(set(got) | set(want)):
            if k not in got:
                return f'{path}.{k}: missing from the build'
            if k not in want:
                return f'{path}.{k}: new in the build'
            found = first_difference(got[k], want[k], f'{path}.{k}')
            if found:
                return found
        return None
    if isinstance(got, list) and isinstance(want, list):
        if len(got) != len(want):
            return f'{path}: {len(got)} items, the golden file has {len(want)}'
        for i, (a, b) in enumerate(zip(got, want)):
            found = first_difference(a, b, f'{path}[{i}]')
            if found:
                return found
        return None
    return None if got == want else f'{path}: {got!r}, the golden file has {want!r}'


def first_differing_line(got: str, want: str) -> str | None:
    a, b = got.splitlines(), want.splitlines()
    for i, (x, y) in enumerate(zip(a, b), 1):
        if x != y:
            return f'line {i}:\n  built:  {x[:200]}\n  golden: {y[:200]}'
    return None if len(a) == len(b) else f'{len(a)} lines, the golden page has {len(b)}'


@pytest.fixture(scope='module', params=gp.SPORTS)
def built(request: pytest.FixtureRequest) -> tuple[str, dict[str, Any], str]:
    data, page = gp.build(request.param)
    return request.param, json.loads(json.dumps(data, sort_keys=True)), page


def test_the_frozen_week_builds_the_golden_payload(built: tuple[str, dict[str, Any], str]) -> None:
    sport, data, _ = built
    want, _ = gp.golden(sport)
    where = first_difference(data, want)
    assert where is None, f'{sport}: the payload differs at {where}. If meant: python -m tests.golden_pages --update'


def test_the_frozen_week_builds_the_golden_page(built: tuple[str, dict[str, Any], str]) -> None:
    sport, _, page = built
    _, want = gp.golden(sport)
    where = first_differing_line(page, want)
    assert where is None, f'{sport}: the page differs at {where}\nIf meant: python -m tests.golden_pages --update'


def test_the_frozen_week_has_games_picks_and_grades() -> None:
    """A snapshot that froze an empty week would pass while comparing nothing."""
    for sport in gp.SPORTS:
        data, _ = gp.golden(sport)
        board = data if sport == 'nhl' else data['board']
        assert len(board['games']) >= 20 and len(board['picks']) >= 20, sport
        assert {p['result'] for p in board['picks'].values()} & {'right', 'wrong', 'correct', 'incorrect', 'win', 'loss'}, sport


def test_the_build_reads_only_the_frozen_week() -> None:
    """While frozen, the site module's paths are the snapshot's, and they come back after."""
    for sport in gp.SPORTS:
        site = gp._site(sport)
        live = site.PATHS
        with gp.frozen(sport) as frozen_site:
            assert frozen_site.PATHS.root == gp.root_of(sport)
        assert site.PATHS is live


def test_the_payload_is_left_out_of_the_golden_page_once() -> None:
    for sport in gp.SPORTS:
        _, page = gp.golden(sport)
        assert page.count(gp.PAYLOAD) == 1 and gp.FONTS in page, sport


def test_first_difference_names_the_path() -> None:
    assert first_difference({'a': [1, {'b': 2}]}, {'a': [1, {'b': 3}]}) == '.a[1].b: 2, the golden file has 3'
    assert first_difference({'a': 1}, {'a': 1, 'c': 0}) == '.c: missing from the build'
    assert first_difference([1], [1, 2]) == ': 1 items, the golden file has 2'
    assert first_difference({'a': 1}, {'a': 1}) is None
