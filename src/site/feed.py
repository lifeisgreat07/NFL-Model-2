"""The public picks feed (Stage 124 item 97): every saved pick still to be played, in every sport,
as an Atom feed at _site/picks.xml that any feed reader can follow.

It reads the same slate the "Next games" strip reads (src/site/home.slate), keeps only the games whose
pick is saved (a preview's lean or a game still waiting for its lock run is not a pick, so it is left
out), and writes one entry a pick: the sport, the game, the side and the chance the leading model gave
it. An entry's id is the game, so a reader shows each pick once however often the site is built. The
feed says what the board says and no more: no stake, no odds, never advice to bet.

    python -m src.site.feed --out _site
"""
from __future__ import annotations

import argparse
from collections.abc import Callable, Iterable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

SITE = 'https://lifeisgreat07.github.io/NFL-Model-2/'
NAME = 'picks.xml'
SPORT_NAMES = {'nfl': 'NFL', 'nhl': 'NHL', 'nba': 'NBA'}


def picks(rows: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """The slate's saved picks, in start order."""
    return sorted((r for r in rows if r.get('k') == 'pick' and r.get('p')), key=lambda r: str(r['t']))


def link(r: Mapping[str, Any]) -> str:
    """The game on its board: the NFL's page opens a game at #game/<key>; the day sports' pages list
    the night's games, so their entries open the page."""
    return f"{SITE}nfl/#game/{r['g']}" if r['s'] == 'nfl' else f"{SITE}{r['s']}/"


def entry(r: Mapping[str, Any], updated: str) -> str:
    sport = SPORT_NAMES.get(str(r['s']), str(r['s']).upper())
    title = f"{sport}: {r['a']} at {r['h']}, {r['p']} {r['c']}%"
    note = ' Close to even: the model calls it nearly a coin flip.' if r.get('e') else ''
    summary = (f"The model's pick for {r['a']} at {r['h']} (starts {r['t']}) is {r['p']}, "
               f"at {r['c']}%.{note} A forecast, not betting advice.")
    return (f"  <entry>\n"
            f"    <id>tag:lifeisgreat07.github.io,2026:pick/{escape(str(r['s']))}/{escape(str(r['g']))}</id>\n"
            f"    <title>{escape(title)}</title>\n"
            f"    <link href=\"{escape(link(r))}\"/>\n"
            f"    <updated>{updated}</updated>\n"
            f"    <summary>{escape(summary)}</summary>\n"
            f"  </entry>\n")


def atom(rows: Iterable[Mapping[str, Any]], now: datetime | None = None) -> str:
    updated = (now or datetime.now(UTC)).strftime('%Y-%m-%dT%H:%M:%SZ')
    body = ''.join(entry(r, updated) for r in picks(rows))
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<feed xmlns="http://www.w3.org/2005/Atom">\n'
            '  <title>Sportalytics picks</title>\n'
            '  <subtitle>Every saved NFL, NHL and NBA pick still to be played. Forecasts, not betting advice.</subtitle>\n'
            f'  <id>{SITE}{NAME}</id>\n'
            f'  <link rel="self" href="{SITE}{NAME}"/>\n'
            f'  <link href="{SITE}"/>\n'
            f'  <updated>{updated}</updated>\n'
            '  <author><name>Sportalytics</name></author>\n'
            f'{body}</feed>\n')


def write(out: Path, rows: Iterable[Mapping[str, Any]], now: datetime | None = None) -> Path:
    path = out / NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(atom(rows, now), encoding='utf-8')
    return path


def add_feed(out: Path, published: set[str], slate: Callable[[], list[dict[str, Any]]] | None = None) -> Path | None:
    """The feed for the build: each published sport's picks only. An extra, like the strip: a failure is
    printed and the site goes out without it."""
    from src.site import home
    try:
        return write(out, [g for g in (slate or home.slate)() if g['s'] in published])
    except Exception as exc:  # the feed's failure leaves every page as built
        print(f'the picks feed was left off: {exc}')
        return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--out', default='_site')
    args = ap.parse_args(argv)
    path = add_feed(Path(args.out), set(SPORT_NAMES))
    print(path or 'no feed written')
    return 0 if path else 1


if __name__ == '__main__':
    raise SystemExit(main())
