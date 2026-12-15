"""The NHL's daily run (Stage 58): save each game's pick before it starts, grade
the ones that have finished.

Each run, in order:

1. **History.** Reads the stored box scores (`data/nhl/history/`) and adds
   any of this season's games that have finished since (`refresh_season`).
2. **Lock.** Asks `GameLock` which of today's and tomorrow's games must be
   saved now. Nothing else is predicted: a held game waits for a later run,
   a started one is never predicted.
3. **Inputs.** For each game to save: the projected goalies (Daily Faceoff,
   matched to the league's player ids through the clubs' rosters), and the
   market's two-way price from the league's odds feed. A goalie the page
   does not name, or that no roster matches, falls back to the goalie the
   rule names (`rule_starters`, Stage 113), and the pick says so. A game with no market price gets Model A
   only, and says that too. Each club's injury list, as context only
   (`src/sports/nhl/injuries.py`); a failed read stores none and the pick
   is saved regardless. The same holds for every optional source: an odds
   feed that is down or slow means every game is priced as missing, and a
   roster that cannot be read sends that club to the rule's goalie, with the
   reason on the pick. Only the schedule and the box scores can stop a run.
   (2026-10-10: an odds-feed timeout ended the 21:00 UTC run before it saved
   anything, and nine games started with no pick, issue #424.)
4. **Models.** Model A and Model B as registered
   (`experiments/nhl/stage56/registry.json`), with the half-life and K the
   backtest chose (`experiments/nhl/stage56/results/confirmation.json`), fitted on every finished
   game since 2015-16 (Model B on those with a market price).
5. **Save.** One file per game, `predictions/nhl/<season>/<game_id>.json`,
   written once and never rewritten: a file already there is left alone.
6. **Grade.** Every saved pick whose game is final is scored;
   a cancelled game is marked cancelled and never counted
   (`results/nhl/graded_<season>.json`).

7. **Standings.** In a run that saves picks, the rest of the regular season
   is simulated from Model A with today's ratings
   (`src/sports/nhl/standings.py`; `results/nhl/standings_<season>.json`).
8. **Page inputs.** Every run writes the season's schedule and today's
   ratings for the NHL's pages (`src/sports/nhl/page_inputs.py`).
9. **v2 shadow.** After the picks are saved, v2's forecasts for the same games
   (`src/sports/nhl/v2_shadow.py`), in `predictions/nhl/<season>-v2/`: never a
   pick, never graded here.

`.github/workflows/nhl-daily.yml` runs this at 14:00 and 21:00 UTC.

Run by hand: python -m src.sports.nhl.daily
"""
from __future__ import annotations

import json
import time
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.core import (
    after_save,
    closing,
    forward_test,
    pick_parts,
    priced,
    reads,
    request_budget,
    schedule_guard,
    season_prices,
)
from src.core.day_picks import grade as grade
from src.core.day_picks import missed as missed
from src.core.day_picks import missed_line as missed_line
from src.core.day_picks import save_once as save_once
from src.core.provenance import code_identity, training
from src.core.sport import GameStatus, sport_paths
from src.sports.nhl import (
    backtest,
    drift,
    goalies,
    history,
    injuries,
    m2,
    market,
    page_inputs,
    ratings,
    roster,
    standings,
    v2_shadow,
    v3_shadow,
)
from src.sports.nhl import schedule as nhl_schedule
from src.sports.nhl.lock import GameLock

PATHS = sport_paths('nhl')
CODE_VERSION = 'nhl-stage56'

Json = Any


def chosen() -> tuple[float, float]:
    """The half-life and K the Stage 56 backtest chose on validation."""
    doc = json.loads((backtest.RESULTS / 'confirmation.json').read_text(encoding='utf-8'))
    return float(doc['H_days']), float(doc['K_shots'])


def refresh_season(season: int, sched: pd.DataFrame, folder: Path = history.HISTORY,
                   get: Callable[[str], bytes] = history.fetch) -> pd.DataFrame:
    """This season's stored box scores plus any final game not stored yet."""
    path = folder / f'boxscores_{season}.csv'
    have = pd.read_csv(path, dtype={'game_id': str}) if path.exists() else pd.DataFrame(columns=list(history.BOX_FIELDS))
    finals = sched[sched['status'] == GameStatus.FINAL.value]
    missing = finals[~finals['game_id'].isin(set(have['game_id']))]
    if missing.empty:
        return have
    new = []
    for gid in missing['game_id']:
        try:
            new.append(history.boxscores(season, get=get, schedule=missing[missing['game_id'] == gid], pause=0))
        except history.HistoryError as exc:
            # Just after the final horn the league's box score can lack the
            # starter flags (seen 2026-10-05: state FINAL, flags None, set
            # once the game is OFF). Not stored, so the next run tries again.
            print(f'box score not settled yet, retried next run: {exc}')
    if not new:
        return have
    out = pd.concat([have, *new], ignore_index=True).sort_values(['game_date', 'game_id'], kind='stable')
    history.write(out, path)
    return out


#: Stage 113: the starts the rule reads -- the club's usual starter is its most frequent in its last
#: RULE_RECENT starts; on a back-to-back, its most frequent OTHER goalie in its last RULE_OTHERS.
RULE_RECENT = 10
RULE_OTHERS = 20


def _most_frequent(ids: Sequence[Any]) -> Any:
    """The id seen most often; a tie goes to the one seen most recently. None for no ids."""
    if not ids:
        return None
    counts = Counter(ids)
    top = max(counts.values())
    return next(i for i in reversed(ids) if counts[i] == top)


def rule_starters(box: pd.DataFrame, slate_day: pd.Timestamp) -> dict[str, tuple[Any, str]]:
    """Each club's goalie when no projected starter can be used, by franchise, from its games
    before `slate_day`: (goalie id, 'back_to_back' or 'usual').

    Stage 113 (Mark, 2026-12-07; an amendment in experiments/nhl/stage58/registry.json). The run
    used to fall back to the club's last starter, which was right for 7 of the 29 saved picks that
    used it. On the second night of a back-to-back the other goalie usually starts, so the rule
    names the club's most frequent other goalie in its last RULE_OTHERS starts; on any other day,
    its most frequent starter in its last RULE_RECENT. Measured on the 2023 to 2026 seasons
    (experiments/nhl/measurements/stage113.json): right for 62% to 66% of team-games against 40%
    to 45% for the last starter, and for 75% to 79% of back-to-backs against 1% to 8%."""
    day = pd.Timestamp(slate_day).normalize().tz_localize(None)
    starts: dict[str, list[tuple[pd.Timestamp, Any]]] = {}
    for g in box.sort_values(['game_date', 'game_id'], kind='stable').itertuples():
        played = pd.Timestamp(g.game_date).normalize().tz_localize(None)
        if played >= day:
            continue
        for club, goalie in ((g.home, g.home_goalie_id), (g.away, g.away_goalie_id)):
            if goalie is not None and not pd.isna(goalie):  # a league id, int (a CSV column with a gap reads as float)
                starts.setdefault(ratings.franchise(club), []).append((played, int(goalie)))
    return {club: rule_for(seen, day) for club, seen in starts.items()}


def rule_for(seen: Sequence[tuple[pd.Timestamp, Any]], day: pd.Timestamp) -> tuple[Any, str]:
    """The rule for one club: `seen` is its (day, starter) list before `day`, oldest first, not empty."""
    last_day, last = seen[-1]
    if (day - last_day).days == 1:
        other = _most_frequent([x for _, x in seen[-RULE_OTHERS:] if x != last])
        if other is not None:
            return other, 'back_to_back'
    return _most_frequent([x for _, x in seen[-RULE_RECENT:]]), 'usual'


def measure_rule(box: pd.DataFrame, seasons: Iterable[int]) -> dict[str, Any]:
    """How often the rule, and the last starter it replaced, named the actual starter, per season:
    every team-game of `seasons` with an earlier start by the club, from the starts before it only.
    Writes nothing: experiments/nhl/measurements/stage113.json holds the figures, and
    tests/test_nhl_daily.py recomputes them from the committed box scores."""
    wanted = set(seasons)
    starts: dict[str, list[tuple[pd.Timestamp, Any]]] = {}
    tally: dict[int, dict[str, int]] = {}
    for g in box.sort_values(['game_date', 'game_id'], kind='stable').itertuples():
        played = pd.Timestamp(g.game_date).normalize().tz_localize(None)
        for club, goalie in ((g.home, g.home_goalie_id), (g.away, g.away_goalie_id)):
            if goalie is None or pd.isna(goalie):
                continue
            seen = starts.setdefault(ratings.franchise(club), [])
            if seen and int(g.season) in wanted:
                t = tally.setdefault(int(g.season), {'team_games': 0, 'rule_right': 0, 'last_right': 0,
                                                     'back_to_backs': 0, 'b2b_rule_right': 0, 'b2b_last_right': 0})
                pick, why = rule_for(seen, played)
                t['team_games'] += 1
                t['rule_right'] += int(pick == int(goalie))
                t['last_right'] += int(seen[-1][1] == int(goalie))
                if (played - seen[-1][0]).days == 1:
                    t['back_to_backs'] += 1
                    t['b2b_rule_right'] += int(pick == int(goalie))
                    t['b2b_last_right'] += int(seen[-1][1] == int(goalie))
            seen.append((played, int(goalie)))
    return {str(s): {**t, 'rule_rate': round(t['rule_right'] / t['team_games'], 4),
                     'last_rate': round(t['last_right'] / t['team_games'], 4),
                     'b2b_rule_rate': round(t['b2b_rule_right'] / max(t['back_to_backs'], 1), 4),
                     'b2b_last_rate': round(t['b2b_last_right'] / max(t['back_to_backs'], 1), 4)}
            for s, t in sorted(tally.items())}


def fit_models(table: pd.DataFrame, k: float) -> tuple[Any, Any]:
    a_cols = ['goal_matchup', 'shot_matchup', backtest.goalie_column(k)]
    model_a = backtest.estimator().fit(table[a_cols], table['home_win'])
    priced = table.dropna(subset=['home_prob'])
    model_b = backtest.estimator().fit(
        priced[a_cols].assign(market_logit=np.log(priced['home_prob'] / (1 - priced['home_prob']))),
        priced['home_win'])
    return model_a, model_b


def fit_before(table: pd.DataFrame, day: pd.Timestamp, k: float, first: int) -> tuple[Any, Any, dict[str, Any]]:
    """Model A, Model B and their provenance, fitted on every final game
    strictly before `day`, the pick's slate day, as the backtest's walk-forward
    fits them. Until Stage 85 item 4 one fit on every final game served the
    whole run, so a 21:00 run fitted on the day's afternoon games before
    picking its evening ones."""
    before = table[pd.to_datetime(table['day']) < day]
    model_a, model_b = fit_models(before, k)
    return model_a, model_b, training(before, first)


def pick_record(game: pd.Series, feats: dict[str, float], k: float, model_a: Any, model_b: Any,
                line: dict[str, Any] | None, goalie_notes: dict[str, Any], now: datetime,
                injury_list: dict[str, Any] | None = None) -> dict[str, Any]:
    a_cols = ['goal_matchup', 'shot_matchup', backtest.goalie_column(k)]
    x = pd.DataFrame([feats])[a_cols]
    p_a = float(model_a.predict_proba(x)[0, 1])
    p_b = None
    # Stage 119 item 61: each model's pick split into a starting point and one term per feature.
    parts: dict[str, Any] = {'model_a': pick_parts.parts(model_a, x), 'model_b': None}
    if line is not None:
        xb = x.assign(market_logit=np.log(line['home_prob'] / (1 - line['home_prob'])))
        p_b = float(model_b.predict_proba(xb)[0, 1])
        parts['model_b'] = pick_parts.parts(model_b, xb)
    lead = p_b if p_b is not None else p_a
    return {
        'game_id': str(game['game_id']), 'season': int(game['season']), 'slate': str(game['slate']),
        'start_utc': pd.Timestamp(game['start_utc']).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'home': game['home'], 'away': game['away'],
        'model_a': round(p_a, 4), 'model_b': None if p_b is None else round(p_b, 4),
        'pick': game['home'] if lead >= 0.5 else game['away'],
        'pick_model': 'model_b' if p_b is not None else 'model_a',
        'features': {key: round(v, 6) for key, v in feats.items()},
        'parts': parts,
        'market': line, 'goalies': goalie_notes, 'injuries': injury_list,
        'saved_utc': now.strftime('%Y-%m-%dT%H:%M:%SZ'), 'code': CODE_VERSION,
    }


def read_injuries(season: int, get: Callable[[str], bytes]) -> injuries.Latest | None:
    """The latest injury list, or None when it cannot be read: injuries are
    context, so their source failing never stops a pick being saved. Club
    names it could not match are said on a DEGRADED line (Stage 83 item 5)."""
    try:
        got = injuries.latest(get(injuries.source(season)))
    except (injuries.InjurySourceError, OSError) as exc:
        print(f'DEGRADED: injuries: not read, picks saved without them: {exc}')
        return None
    if got.unknown:
        print(f'DEGRADED: injuries: clubs not recognised, their players left out: {got.unknown}')
    return got


def _read_feed(get: Callable[[str], bytes], now: datetime,
               source: str) -> tuple[list[dict[str, Any]], list[str], str | None]:
    """(rows, reasons a game has none, why the feed could not be read or None), printing nothing."""
    try:
        rows, missing = market.parse(json.loads(get(source)), now, source)
        return rows, missing, None
    except (OSError, ValueError) as exc:
        return [], [f'odds feed not read, every pick made without a price: {exc}'], str(exc)


def read_market(get: Callable[[str], bytes], now: datetime) -> tuple[list[dict[str, Any]], list[str]]:
    """The odds feed's prices and the reasons a game has none. A feed that
    cannot be read prices no game, and every pick is made by Model A and
    says so; it never stops a pick being saved."""
    rows, missing, error = _read_feed(get, now, market.SOURCE)
    if error is not None:
        print(f'DEGRADED: odds feed: not read, every pick made without a price: {error}')
    return rows, missing


#: Seconds between reads of the US feed while it prices none of the games locking.
MARKET_RETRY_WAITS = (60, 60)
#: How the run waits between those reads; looked up at each call, so a test driving the
#: whole run can make the waits instant.
_sleep: Callable[[float], None] = time.sleep


def read_locking_market(get: Callable[[str], bytes], now: datetime, locking: Iterable[Any],
                        sleep: Callable[[float], None] | None = None,
                        waits: Sequence[float] = MARKET_RETRY_WAITS) -> tuple[list[dict[str, Any]], list[str]]:
    """The prices for a run that locks games (Mark, 2026-11-28).

    The US feed (DraftKings) first. While it prices none of the games locking it
    is read again after each of `waits`; then, if it still prices none of them,
    the Canada feed (FanDuel), used only when it prices at least one. The run
    says which it used; each row, and so each pick, names its book and feed.
    With neither, the US feed's answer is returned as before: an unreadable
    feed is a DEGRADED line here, an empty one is `priced.unpriced_line`'s.
    Each read is stamped with the run's time plus the waits so far."""
    want = {str(g) for g in locking}
    pause = sleep if sleep is not None else _sleep

    def priced_any(rows: list[dict[str, Any]]) -> bool:
        return bool(want & {str(r['game_id']) for r in rows})

    elapsed = 0.0
    rows, missing, error = _read_feed(get, now, market.SOURCE)
    for wait in waits:
        if not want or priced_any(rows):
            break
        print(f'market: the US feed priced none of the {len(want)} games locking; read again in {wait:g} s')
        pause(wait)
        elapsed += wait
        rows, missing, error = _read_feed(get, now + timedelta(seconds=elapsed), market.SOURCE)
    if want and not priced_any(rows):
        ca_rows, ca_missing, ca_error = _read_feed(get, now + timedelta(seconds=elapsed), market.FALLBACK)
        if priced_any(ca_rows):
            book = ca_rows[0].get('book') or 'the Canada feed'
            print(f'market: the US feed priced none of the {len(want)} games locking after {len(waits) + 1} reads; '
                  f"the league's Canada feed ({book}) priced "
                  f"{len(want & {str(r['game_id']) for r in ca_rows})} and is used; each pick names its book")
            return ca_rows, ca_missing
        # Stage 108 item 2: the log said nothing when the Canada feed was tried and priced
        # none either (2026-11-29 14:01 UTC), so a DEGRADED price line read as if it had not been.
        print(f"market: the league's Canada feed priced none of the {len(want)} games locking either"
              + (f' (not read: {ca_error})' if ca_error is not None else ''))
    if error is not None:
        print(f'DEGRADED: odds feed: not read, every pick made without a price: {error}')
    return rows, missing


#: Seconds between reads of Daily Faceoff's goalie page while it cannot be fetched.
GOALIE_RETRY_WAITS = (60, 60)


def read_goalie_page(get: Callable[[str], bytes], day: str, sleep: Callable[[float], None] | None = None,
                     waits: Sequence[float] = GOALIE_RETRY_WAITS) -> bytes:
    """Daily Faceoff's starting-goalie page for `day` (Stage 108 item 1).

    The page answers GitHub's runners with a 403 now and then (3 of 116 NHL
    daily runs from 2026-11-01 to 11-29, each an evening run; Mark's PC read
    it at once on 11-29), and a locking run that cannot read it saves its
    picks on each club's fallback goalie. So a fetch that fails is tried again
    after each of `waits`, and the last failure is raised as before. Only a
    fetch is retried: a page that answers in a shape `parse_faceoff` refuses
    is not a passing block."""
    pause = sleep if sleep is not None else _sleep
    for wait in waits:
        try:
            return get(f'{goalies.SOURCE}/{day}')
        except OSError as exc:
            print(f'goalies for {day}: {exc}; read again in {wait:g} s')
            pause(wait)
    return get(f'{goalies.SOURCE}/{day}')


def espn_events(scoreboard: Any) -> dict[tuple[str, str], str]:
    """ESPN's event id for each game on one day's scoreboard, by (home, away) in the league's codes
    (Stage 114: the closing price is read by ESPN's id)."""
    out: dict[tuple[str, str], str] = {}
    for ev in (scoreboard or {}).get('events') or []:
        comp = (ev.get('competitions') or [{}])[0]
        teams = {c.get('homeAway'): ((c.get('team') or {}).get('abbreviation') or '') for c in comp.get('competitors') or []}
        if 'home' in teams and 'away' in teams:
            home = history.ESPN_ABBR.get(teams['home'], teams['home'])
            away = history.ESPN_ABBR.get(teams['away'], teams['away'])
            out[(home, away)] = str(ev['id'])
    return out


def read_rosters(clubs: set[str], get: Callable[[str], bytes]) -> dict[str, list[tuple[int, str]] | None]:
    """Each club's goalies, or None for a club whose roster cannot be read:
    that club's goalie falls back to the rule's goalie, and the pick says why."""
    out: dict[str, list[tuple[int, str]] | None] = {}
    for club in sorted(clubs):
        try:
            out[club] = roster.goalies_of(json.loads(get(roster.ROSTER.format(club=club))))
        except (OSError, ValueError) as exc:
            print(f'DEGRADED: roster for {club}: not read, the rule\'s goalie is used: {exc}')
            out[club] = None
    return out


def recently_started(sched: pd.DataFrame, now: datetime) -> tuple[str, ...]:
    """Every game of yesterday's and today's slates (Eastern) that has started.

    Stage 92 item 11 (audit 7, R11): the run used to check only the games of
    the slates it was deciding, today's and tomorrow's, so a game of
    yesterday's slate that started after the last run that could have saved it
    was never named. Postponed and cancelled games are not started."""
    today = pd.Timestamp(now).tz_convert('America/New_York').normalize()
    days = {str((today - pd.Timedelta(days=1)).date()), str(today.date())}
    return GameLock().decide(sched[sched['slate'].isin(days)], now).started


def drift_rows(folder: Path, sched: pd.DataFrame) -> list[tuple[float | None, int | None]]:
    """(Model A's home probability, home won) for every saved pick whose game
    is final."""
    finals = sched[sched['status'] == GameStatus.FINAL.value].set_index('game_id')
    keyed: list[tuple[tuple[str, str], tuple[float | None, int | None]]] = []
    for path in sorted(folder.glob('*.json')):
        pick = json.loads(path.read_text(encoding='utf-8'))
        if pick['game_id'] in finals.index:
            keyed.append(((pick.get('start_utc') or '', pick['game_id']),
                          (pick.get('model_a'), int(finals.loc[pick['game_id'], 'home_win']))))
    # Stage 85 item 1: in the order the games started, so a registered look's
    # first n picks are the first n games played, not the first n game ids.
    return [row for _, row in sorted(keyed, key=lambda kr: kr[0])]


def drift_days(folder: Path, sched: pd.DataFrame) -> list[str]:
    """Stage 95 item 32: each `drift_rows` row's slate day, in the same order."""
    finals = sched[sched['status'] == GameStatus.FINAL.value].set_index('game_id')
    keyed = []
    for path in sorted(folder.glob('*.json')):
        pick = json.loads(path.read_text(encoding='utf-8'))
        if pick['game_id'] in finals.index:
            keyed.append(((pick.get('start_utc') or '', pick['game_id']), str(pick['slate'])))
    return [day for _, day in sorted(keyed, key=lambda kd: kd[0])]


def write_standings(sched: pd.DataFrame, games: pd.DataFrame, rated: ratings.DayRatings, model_a: Any,
                    k: float, as_of: str, season: int, n_sim: int = 10000) -> Path:
    """The standings odds (Stage 57 item 3) from this run's Model A, written
    to `results/nhl/standings_<season>.json`. Overtime and shootout shares
    come from this season and the last."""
    cols = ['goal_matchup', 'shot_matchup', backtest.goalie_column(k)]
    probs = standings.unplayed_probabilities(
        sched, lambda h, a: rated.matchup(h, a, None, None, [k]), model_a, cols)
    ot = standings.overtime_share(games[games['season'] >= season - 1])
    table = standings.simulate(sched, probs, ot, n_sim=n_sim)
    out = PATHS.results / f'standings_{season}.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(standings.to_json(table, as_of, n_sim, ot), indent=1) + '\n', encoding='utf-8')
    return out


def write_page_inputs(sched: pd.DataFrame, games: pd.DataFrame, folder: Path, h: float, k: float,
                      today: pd.Timestamp, season: int) -> None:
    """The schedule and the ratings as they stand, for the NHL's pages
    (`src/sports/nhl/page_inputs.py`). Written every run."""
    day = today.tz_localize(None)
    rated = ratings.day_ratings(games[games['day'] < day], day, h)
    recent = games[games['season'] >= season - 1]
    goalies_seen = pd.concat([recent['home_goalie_id'], recent['away_goalie_id']]).dropna()
    picks = [json.loads(p.read_text(encoding='utf-8')) for p in sorted(folder.glob('*.json'))] if folder.exists() else []
    as_of = str(today.date())
    page_inputs.write(PATHS.results / f'schedule_{season}.json', page_inputs.schedule_json(sched, as_of))
    clubs = set(sched['home']) | set(sched['away'])
    page_inputs.write(PATHS.results / f'ratings_{season}.json', page_inputs.ratings_json(
        rated, k, clubs, goalies_seen, page_inputs.goalie_names(picks), as_of))


def main(now: datetime | None = None, get: Callable[[str], bytes] = history.fetch) -> int:
    now = now or datetime.now(UTC)
    # Stage 116 item 17: with READS_DIR set (the workflow), every body read is kept for a replay.
    get = reads.record(get)
    season = nhl_schedule.current_season(now)
    # Stage 93 item 18: retried like the history and odds reads, and under a budget.
    sched = nhl_schedule.load_schedule(season, get=request_budget.Budget().wrap(lambda u: json.loads(get(u))))
    # Stage 91 item 2: an empty or shrunken feed stops the run before anything is written.
    schedule_guard.check(len(sched), PATHS.results / f'schedule_{season}.json')
    first = backtest.registry()['protocol']['training_from_season']
    past = backtest.load_history(first, season - 1)
    current = refresh_season(season, sched, get=reads.record(history.fetch))
    # Stage 85 item 5: this season's games enter Model B's training rows with
    # the price the runs recorded, the last read before each game started.
    recorded = season_prices.read(PATHS.data / 'lines' / f'{season}.json')
    current = current.assign(home_prob=current['game_id'].astype(str).map(recorded))
    games = ratings.prepare(pd.concat([past, current], ignore_index=True))
    h, k = chosen()

    today = pd.Timestamp(now).tz_convert('America/New_York').normalize()
    days = {str(today.date()), str((today + pd.Timedelta(days=1)).date())}
    slate = sched[sched['slate'].isin(days)]
    decision = GameLock().decide(slate, now)
    folder = PATHS.predictions / str(season)
    # Every run builds the feature table: the picks are fitted on it, and M2
    # (Stage 84 item 4) refits on it whether or not this run saves a pick.
    table = ratings.features(games, h, [k]).merge(games[['game_id', 'home_prob']], on='game_id', how='left')
    if decision.lock:
        fitted: dict[pd.Timestamp, tuple[Any, Any, dict[str, Any]]] = {}
        lines, missing = read_locking_market(get, now, decision.lock)
        for m in missing:
            print(f'market: {m}')
        market.record(lines, PATHS.data / 'lines' / f'{season}.json')
        line_by_id = {r['game_id']: r for r in lines}
        projected = {}
        # Stage 92 item 7: a goalie page that cannot be read for a day with games locking costs
        # those picks their projected starters, so it is a DEGRADED line; another day's is not.
        # A page that cannot be fetched at all is the same (OSError: urllib's HTTPError and URLError
        # are both one), as the injury, odds and roster reads already treat theirs: on 2026-11-21 a 403
        # from this page ended the 21:00 UTC run before it saved any pick, and six games went unpicked (#796).
        locking_days = set(slate[slate['game_id'].isin(decision.lock)]['slate'].astype(str))
        for day in sorted(days):
            try:
                # Stage 108 item 1: a day with games locking is read again after a failed fetch;
                # another day's page is read once, as before, since nothing is picked from it yet.
                page = read_goalie_page(get, day, waits=GOALIE_RETRY_WAITS if day in locking_days else ())
                rows = goalies.parse_faceoff(page.decode('utf-8', 'replace'), now)
                attached = goalies.attach_games(rows, sched[sched['slate'] == day].to_dict('records'))
            except (goalies.GoalieSourceError, OSError) as exc:
                print(f"{'DEGRADED: ' if day in locking_days else ''}goalies for {day}: {exc}")
                continue
            goalies.record(attached, PATHS.data / 'goalies' / f'{season}.json')
            projected.update({r['game_id']: r for r in attached})
        locking = slate[slate['game_id'].isin(decision.lock)]
        # Stage 92 item 7: a feed that answered but priced none of the locking games says so.
        unpriced = priced.unpriced_line(locking['game_id'], (r['game_id'] for r in lines))
        if unpriced and not any(m.startswith('odds feed not read') for m in missing):
            print(unpriced)
        rosters = read_rosters(set(locking['home']) | set(locking['away']), get)
        fallback: dict[pd.Timestamp, dict[str, tuple[Any, str]]] = {}  # rule_starters by slate day
        injury_table = read_injuries(season, get)
        rated = ratings.day_ratings(games[games['day'] < today.tz_localize(None)], today.tz_localize(None), h)
        goalie_ids: dict[str, tuple[Any, Any]] = {}
        saved_now: set[str] = set()
        for _, g in locking.iterrows():
            day = pd.Timestamp(str(g['slate']))
            if day not in fitted:
                fitted[day] = fit_before(table, day, k, first)
            model_a, model_b, trained = fitted[day]
            trained = trained | code_identity('nhl')  # Stage 95 item 39
            notes, ids = {}, {}
            proj = projected.get(str(g['game_id']), {})
            for side in ('home', 'away'):
                name, club_goalies = proj.get(f'{side}_goalie'), rosters.get(g[side])
                if not name or club_goalies is not None:
                    pid, why = roster.match(name, club_goalies or [])
                else:
                    pid, why = None, f'{name} is projected, but the roster was not read'
                if pid is None:
                    if day not in fallback:
                        fallback[day] = rule_starters(games, day)
                    pid, reason = fallback[day].get(ratings.franchise(g[side]), (None, 'usual'))
                    notes[side] = {'player_id': pid, 'basis': 'rule', 'rule': reason, 'note': why}
                    # His name from the club's roster, when it was read, so the card names him.
                    named = [n for i, n in (club_goalies or []) if pid is not None and i == pid]
                    if named:
                        notes[side]['name'] = named[0]
                else:
                    notes[side] = {'player_id': pid, 'name': proj.get(f'{side}_goalie'),
                                   'status': proj.get(f'{side}_status'), 'basis': 'projected',
                                   'report': proj.get(f'{side}_report')}
                ids[side] = pid
            feats = rated.matchup(g['home'], g['away'], ids['home'], ids['away'], [k])
            goalie_ids[str(g['game_id'])] = (ids['home'], ids['away'])
            injury_list = None if injury_table is None else injuries.for_game(
                injury_table.day, injury_table.table, g['home'], g['away'], now, injury_table.unknown)
            record = pick_record(g, feats, k, model_a, model_b, line_by_id.get(str(g['game_id'])), notes, now,
                                 injury_list) | trained
            fresh = save_once(record, folder)
            if fresh:
                saved_now.add(str(record['game_id']))
            print(('saved ' if fresh else 'already saved ') + record['game_id'])
        # Stage 91 item 3: from here on the picks are saved, and no step may lose them.
        standings = after_save.guarded('standings', write_standings, sched, games, rated, model_a, k,
                                       str(today.date()), season)
        if standings is not None:
            print(f'standings: {standings}')
        # Stage 95 item 36: v2's shadow forecasts for the games just saved, never a pick
        # (experiments/nhl/stage95_v2/registry.json, forward_test.shadow).
        # Audit 8 B2: only the games whose pick this run saved. A game an earlier run saved gets no shadow
        # later, with a later price (the registration: the same run, the same moment, nothing backfilled).
        shadow = after_save.guarded(
            'v2 shadow', v2_shadow.save, locking[locking['game_id'].astype(str).isin(saved_now)], line_by_id, goalie_ids, pd.concat([past, current], ignore_index=True),
            v2_shadow.history_market(first, season - 1, PATHS.data / 'lines' / f'{season}.json'), sched,
            PATHS.predictions / f'{season}-v2', now, first)
        if shadow is not None:
            print(f'v2 shadow: {len(shadow)} saved')
        # Stage 105: v3's shadow forecasts beside v2's, for the same games, never a pick
        # (experiments/nhl/stage105_v3/registry.json, forward_test.shadow).
        v3s = after_save.guarded(
            'v3 shadow', v3_shadow.save, locking[locking['game_id'].astype(str).isin(saved_now)], line_by_id,
            goalie_ids, pd.concat([past, current], ignore_index=True),
            v2_shadow.history_market(first, season - 1, PATHS.data / 'lines' / f'{season}.json'), sched,
            PATHS.predictions / f'{season}-v3', now, first)
        if v3s is not None:
            print(f'v3 shadow: {len(v3s)} saved')
    def write_grades() -> list[dict[str, Any]]:
        graded = grade(folder, sched)
        out = PATHS.results / f'graded_{season}.json'
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(graded, indent=1) + '\n', encoding='utf-8')
        return graded

    def write_drift() -> None:
        spec = drift.baseline()
        rows = drift_rows(folder, sched)
        losses = drift.per_game_log_loss(rows)
        days = drift.kept_days(rows, drift_days(folder, sched))   # Stage 95 item 32
        flagged = drift.flags(losses, spec, days)
        mean = (sum(losses) / len(losses)) if losses else None
        # Stage 95 item 33: the other direction a leak shows in, said rather than flagged.
        leak = drift.leak_direction(mean, len(losses), spec['baseline']['value'], drift.spread_range(),
                                    spec['rule']['checkpoints'][0], drift.leaked_picks(folder))
        (PATHS.results / f'drift_{season}.json').write_text(json.dumps(
            {'games': len(losses), 'mean_log_loss': mean,
             'baseline': spec['baseline']['value'], 'flagged': flagged,
             'looks': drift.looks(losses, spec, days), 'next_look': drift.next_look(len(losses), spec), 'leak': leak},
            indent=1) + '\n', encoding='utf-8')
        for line in drift.leak_lines(leak):
            print(line)
        if flagged:
            print('DRIFT CHECK: FLAGGED (Model A log loss is significantly above its backtest)')

    def write_forward() -> None:
        # Stage 84 item 1: the registered forward test, on every saved pick whose game is final.
        fwd = forward_test.write(PATHS.results / f'forward_{season}.json', 'nhl', season,
                                 'experiments/nhl/stage58/registry.json', folder, sched,
                                 games[['day', 'home_score', 'away_score']])
        print(f"forward test: {fwd['graded_picks']} graded picks through {fwd['through']}")
        # Stage 95 item 36: the deciding file, frozen once when the regular season is over.
        frozen = forward_test.freeze(PATHS.results / f'forward_{season}.json', sched, str(now.date()))
        if frozen is not None:
            print(f'forward test: the regular season is over; the deciding file is {frozen.name}')

    def write_m2() -> None:
        # Stage 84 item 4: Stage 56's M2, the projected starter against the actual one.
        m2_out = m2.write(PATHS.results / f'm2_{season}.json', forward_test.read_picks(folder), games, table,
                          current, h, k, fit_models)
        print(f"M2: {m2_out['graded']} graded games")

    # Stage 91 item 3: each step below runs after the picks are saved; a failure prints
    # DEGRADED (which raises an issue) and the run goes on to commit the picks.
    def write_closing() -> None:
        # Stage 114: each final game's closing price from ESPN, read once after the game, and the
        # picks' closing line value (src/core/closing.py). ESPN names a game by its own event id,
        # found on that day's scoreboard by both clubs, as the market history was (history.espn_season).
        picks = forward_test.read_picks(folder)
        finals = sched[sched['status'] == GameStatus.FINAL.value]
        path = PATHS.data / 'closing' / f'{season}.json'
        events: dict[str, dict[tuple[str, str], str]] = {}

        def read(p: dict[str, Any]) -> dict[str, Any] | None:
            day = str(p['slate'])
            if day not in events:
                events[day] = espn_events(json.loads(get(history.ESPN_SCOREBOARD.format(d=day.replace('-', '')))))
            event = events[day].get((p['home'], p['away']))
            if event is None:
                return None
            odds = json.loads(get(history.ESPN_ODDS.format(e=event)))
            return closing.espn_close(odds, (p.get('market') or {}).get('book'))

        added, tried = closing.collect(picks, set(finals['game_id'].astype(str)), path, read)
        outcomes = {str(r.game_id): int(r.home_win) for r in finals.itertuples() if not pd.isna(r.home_win)}
        out = closing.write_summary(PATHS.results / f'clv_{season}.json', 'nhl', season, picks,
                                    closing.read_closes(path), outcomes)
        print(f'closing prices: {added} added of {tried} read; {out["picks_with_close"]} picks with a close, '
              f'mean closing line value {out["mean_clv_points"]} points')

    graded = after_save.guarded('grading', write_grades) or []
    after_save.guarded('closing prices', write_closing)
    after_save.guarded('page inputs', write_page_inputs, sched, games, folder, h, k, today, season)
    after_save.guarded('drift check', write_drift)
    after_save.guarded('forward test', write_forward)
    after_save.guarded('M2', write_m2)
    lost = missed_line(sorted(set(decision.started) | set(recently_started(sched, now))), folder)
    if lost:
        print(lost)
    print(f'lock {len(decision.lock)}, hold {len(decision.hold)}, started {len(decision.started)}; '
          f'graded {sum(r["result"] in ("correct", "wrong") for r in graded)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
