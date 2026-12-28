/* The day boards' shared functions (Stage 87 item 1; decision 0006).
   The NHL and NBA pages carried byte-identical copies of these; each page now
   includes this file before its own script, in the same <script> block, so a
   fix lands on both boards at once. A function that differs between the sports
   stays in that sport's nhl.js or nba.js. */

function stateHtml(kind, title, text){
  return `<div class="state state--${kind}" role="status"><span class="state-title">${title}</span>${text ? `<p>${text}</p>` : ''}</div>`;
}

function setScrollStop(el, scrolls){
  const attrs = {tabindex: () => '0', role: () => 'region', 'aria-label': scrollStopLabel};
  const marked = el.hasAttribute('data-scroll-stop');
  const added = marked ? el.getAttribute('data-scroll-stop').split(' ').filter(Boolean) : [];
  if(scrolls && !el.querySelector(FOCUSABLE_INSIDE)){
    for(const [name, value] of Object.entries(attrs)){
      if(added.includes(name)) el.setAttribute(name, value(el));
      else if(!el.hasAttribute(name)){ el.setAttribute(name, value(el)); added.push(name); }
    }
    el.setAttribute('data-scroll-stop', added.join(' '));
  } else if(marked){
    added.forEach(name => el.removeAttribute(name));
    el.removeAttribute('data-scroll-stop');
  }
}

function fitTables(){
  document.querySelectorAll('.table-wrap').forEach(w => {
    const t = w.querySelector('table');
    if(!t || !w.clientWidth) return;
    const fits = t.offsetWidth <= w.clientWidth;
    w.classList.toggle('fits', fits);
    setScrollStop(w, !fits);
  });
}

/* Stage 77 item 32 (the 2026-10-13 audit's B1): the board's eyebrow names the
   week it shows. Before opening night the board opens on the week of the
   first games, and it said "This Week" over "Week of Oct 19" on the 13th. */
function weekEyebrow(week, thisWeek){
  if(week === thisWeek) return 'This Week';
  const next = dayDate(thisWeek);
  next.setUTCDate(next.getUTCDate() + 7);
  if(week === dayIso(next)) return 'Next Week';
  return week > thisWeek ? 'Coming Up' : 'Earlier';
}

function markerPath(shape, cx, cy, r){
  const s = r * 0.92;
  if(shape === 'square') return `<rect x="${(cx-s).toFixed(1)}" y="${(cy-s).toFixed(1)}" width="${(2*s).toFixed(1)}" height="${(2*s).toFixed(1)}" rx="1"`;
  if(shape === 'triangle') return `<polygon points="${cx},${(cy-r*1.15).toFixed(1)} ${cx+r},${(cy+r*0.75).toFixed(1)} ${cx-r},${(cy+r*0.75).toFixed(1)}"`;
  return `<circle cx="${cx}" cy="${cy}" r="${r}"`;
}

function side(pHome, g){
  if(pHome === null || pHome === undefined) return null;
  if(Math.abs(pHome - 50) < EVEN_BAND) return {team: null, pct: Math.max(pHome, 100 - pHome)};
  return pHome >= 50 ? {team: g.home, pct: pHome} : {team: g.away, pct: 100 - pHome};
}

function sideText(s){ return s.team ? `${s.team} ${Math.round(s.pct)}%` : `even (${Math.round(s.pct)}%)`; }
/* The saved pick and the chance its leading model gave it, as the row and
   the card both print it (Stage 75 item 2): "TOR 63%", or "TOR 51% · even"
   inside EVEN_BAND, where the card's headline used to call the game too
   close beside a row that said "TOR 51%". */
function pickText(g, p){
  const lead = p.b !== null && p.b !== undefined ? p.b : p.a;
  const chance = Math.round((p.pick === g.home ? lead : 1 - lead) * 100);
  return `${p.pick} ${chance}%${Math.abs(lead * 100 - 50) < EVEN_BAND ? ' · even' : ''}`;
}

function lanes(vals){
  const keys = Object.keys(vals).filter(k => vals[k] !== null && vals[k] !== undefined);
  const out = {};
  keys.forEach(k => { out[k] = keys.some(o => o !== k && Math.abs(vals[o] - vals[k]) < NEAR) ? LANE[k] : 0; });
  return out;
}

function american(p){ return p > 0 ? `+${p}` : `−${Math.abs(p)}`; }
function endTeam(abbr){
  const src = logo(abbr);
  const img = src ? `<img class="card-end-logo" src="${src}" alt="" loading="lazy" referrerpolicy="no-referrer" data-hide-on-error>` : '';
  return `<span class="card-end-team">${img}${abbr}</span>`;
}

function badge(picked, result){
  if(!picked) return '<span class="pick-badge placeholder"></span>';
  const graded = result === 'correct' || result === 'wrong';
  const state = !graded ? 'picked' : (result === 'correct' ? 'correct' : 'incorrect');
  const path = state === 'incorrect' ? '<path d="M6 6l12 12M18 6L6 18"/>' : '<path d="M20 6L9 17l-5-5"/>';
  return `<span class="pick-badge ${state}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round">${path}</svg></span>`;
}

/* A model's side is the side of 50% its chance for the home team falls on,
   the rule the saved pick follows (exactly 50% picks the home team). */
function modelSide(prob, g){ return prob === null || prob === undefined ? null : (prob >= 0.5 ? g.home : g.away); }
function winnerOf(g){
  if(g.status !== 'final' || g.hs === null || g.hs === undefined || g.as === null || g.as === undefined || g.hs === g.as) return null;
  return g.hs > g.as ? g.home : g.away;
}

function weekDays(week){
  const out = [];
  const d = dayDate(week);
  for(let i = 0; i < 7; i++){ out.push(dayIso(d)); d.setUTCDate(d.getUTCDate() + 1); }
  return out;
}

function defaultDay(week, games, today){
  if(weekDays(week).includes(today)) return today;
  const days = [...new Set(games.map(g => g.day))].sort();
  return days[0] || week;
}

/* "14 games, picks 9-5", from the saved picks' grades, "so far" while some are still to be graded (audit 9
   D13: "9 of 14 correct so far" read as the same count as the forecasters' records beside it, each of which
   is over the games that forecaster called). */
function daySummary(games, picks){
  const n = games.length;
  if(!n) return 'No games this day.';
  const graded = games.map(g => picks[g.id]).filter(p => p && (p.result === 'correct' || p.result === 'wrong'));
  const right = graded.filter(p => p.result === 'correct').length;
  let s = `${n} game${n === 1 ? '' : 's'}`;
  if(graded.length) s += `, picks ${right}–${graded.length - right}${graded.length < n ? ' so far' : ''}`;
  else {
    const locked = games.filter(g => picks[g.id]).length;
    if(locked) s += `, ${locked} locked`;
  }
  return s;
}

/* The season's games and picks come in columns, each field's name written
   once (src/core/columns.py says how and why). unpackBoard turns them back
   into the objects the page reads, before anything reads them. A row without
   a field stays without it, which is not the same as null, and a value kept
   once for many rows is copied for each. A part that is not packed is left
   as it is: the browser checks rewrite a page's data as plain JSON. */
function columnValues(c){
  if(Array.isArray(c)) return c;
  if(c.i) return c.i.map(i => {
    const v = i < 0 ? undefined : c.v[i];
    return v && typeof v === 'object' ? JSON.parse(JSON.stringify(v)) : v;
  });
  const rows = Array.from({length: c.n}, () => ({}));
  for(const name of Object.keys(c.c)) columnValues(c.c[name]).forEach((v, i) => { if(v !== undefined) rows[i][name] = v; });
  if(!c.at) return rows;
  const out = new Array(c.len).fill(undefined);
  c.at.forEach((at, i) => { out[at] = rows[i]; });
  return out;
}
function unpackBoard(board){
  for(const part of ['games', 'picks', 'proof', 'shots']){
    const p = board[part];
    if(!p || !p.$x) continue;
    const values = columnValues(p.$x);
    board[part] = p.$k ? Object.fromEntries(p.$k.map((id, i) => [id, values[i]])) : values;
  }
  return board;
}

/* Stage 75 item 3: an opened card is brought on screen. A row near the
   bottom of a phone opened its card below the fold and never scrolled
   (NHL card 612 to 1052 px, NFL 704 to 1195 px, on an 844 px phone). 'nearest'
   leaves a card that is already in view where it is.
   A game's own address opens its card while the web fonts are still loading;
   when they arrive the text above and in it reflows and pushes the card back
   off the screen (24 px on a 900 px window, Stage 119). So on arrival it
   jumps rather than glides, and is revealed once more when the fonts are in,
   unless the reader has touched the page meanwhile (their input is the sign:
   the scroll position moves by a pixel on its own as the text settles). */
function revealOpened(panel){
  const arriving = !!document.fonts && document.fonts.status === 'loading';
  const still = arriving || (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches);
  panel.scrollIntoView({block: 'nearest', behavior: still ? 'auto' : 'smooth'});
  if(!arriving) return;
  let moved = false;
  ['wheel', 'touchstart', 'pointerdown', 'keydown'].forEach(t => window.addEventListener(t, () => { moved = true; }, {once: true, passive: true}));
  document.fonts.ready.then(() => { if(!moved && panel.isConnected) panel.scrollIntoView({block: 'nearest'}); });
}

function stepWeek(by){
  const i = WEEK_KEYS.indexOf(currentWeek) + by;
  if(i < 0 || i >= WEEK_KEYS.length) return;
  currentWeek = WEEK_KEYS[i];
  renderBoard();
  replaceRoute('board');
}

/* Stage 80 item 57 (the 2026-10-13 audit's F11): on the day board [ and ]
   step a day and Shift with them a week. A day past the week's edge opens
   the next week on its first day (the week before on its last). */
function stepDay(by){
  const days = weekDays(currentWeek);
  const i = days.indexOf(currentDay) + by;
  if(i >= 0 && i < days.length){
    currentDay = days[i];
  } else {
    const w = WEEK_KEYS.indexOf(currentWeek) + by;
    if(w < 0 || w >= WEEK_KEYS.length) return;
    currentWeek = WEEK_KEYS[w];
    const next = weekDays(currentWeek);
    currentDay = by > 0 ? next[0] : next[next.length - 1];
  }
  renderBoard();
  replaceRoute('board');
}

/* Which way a key steps, and whether a week: Shift+[ arrives as "{". */
function dayKeyStep(e){
  if(e.ctrlKey || e.metaKey || e.altKey) return null;
  const by = e.key === '[' || e.key === '{' ? -1 : e.key === ']' || e.key === '}' ? 1 : 0;
  return by ? {by, week: e.shiftKey || e.key === '{' || e.key === '}'} : null;
}

/* Stage 79 item 46: a graded pick as src/core/accuracy.js reads it. */
function accGames(graded){
  return graded.map(({p, g}) => ({day: g.day, a: p.a, b: p.b, m: p.market ? p.market.prob : null,
    home: winnerOf(g) === g.home, c: pickChance(p, g), right: p.result === 'correct'}));
}

/* Audit 9 D8: Season Accuracy's "Every graded pick" was one table of every graded pick, 273 rows on the NHL by
   mid-November and a row more each game; by spring it would pass a thousand on a phone, and nothing below it could
   be reached in practice. The last seven game days show; every other graded pick is one tap below, and every one
   of them is a CSV download, as the NFL's page offers. Nothing is left out. `list` is newest first. */
const GRADED_RECENT_DAYS = 7;
function gradedRow(x){
  return `<tr><td>${FMT_MONTHDAY.format(dayDate(x.g.day))}</td><td>${escapeHtml(x.g.away)} at ${escapeHtml(x.g.home)}</td><td>${escapeHtml(x.p.pick)}</td><td>${x.p.by === 'model_b' ? 'Model B' : 'Model A'}</td><td><span class="graded-tag ${x.p.result === 'correct' ? 'correct' : 'incorrect'}">${x.p.result === 'correct' ? 'Correct' : 'Missed'}</span></td></tr>`;
}
function gradedCsv(list){
  const cell = v => /[",\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v);
  const rows = list.map(x => [x.g.day, x.g.away, x.g.home, x.p.pick, x.p.by === 'model_b' ? 'Model B' : 'Model A',
                              x.p.result === 'correct' ? 'Correct' : 'Missed'].map(cell).join(','));
  return ['date,away,home,pick,model,result', ...rows].join('\n') + '\n';
}
function gradedListHtml(list, sport){
  const days = [...new Set(list.map(x => x.g.day))].slice(0, GRADED_RECENT_DAYS);
  const recent = list.filter(x => days.includes(x.g.day)), older = list.filter(x => !days.includes(x.g.day));
  const table = (rows, caption) => `<div class="table-wrap"><table class="metrics-table ${sport}-table"><caption class="visually-hidden">${caption}</caption>
    <thead><tr><th scope="col">Date</th><th scope="col">Game</th><th scope="col">Pick</th><th scope="col">Model</th><th scope="col">Result</th></tr></thead>
    <tbody>${rows.map(gradedRow).join('')}</tbody></table></div>`;
  const csv = `<a class="btn btn-link graded-csv" download="${sport}-graded-picks.csv" href="data:text/csv;charset=utf-8,${encodeURIComponent(gradedCsv(list))}">Every graded pick (CSV)</a>`;
  const said = older.length
    ? `The last ${days.length} game days below, ${recent.length} of the ${list.length} graded picks; the other ${older.length} are one tap further down.`
    : `All ${list.length} graded picks.`;
  return `<h2 class="section-title">Every graded pick</h2>
    <p class="${sport}-lede">${said} ${csv}</p>
    ${table(recent, older.length ? 'Graded picks, the last game days' : 'Graded picks')}
    ${older.length ? `<details class="disclosure graded-more"><summary>Show the other ${older.length} graded picks</summary>${table(older, 'Graded picks, earlier days')}</details>` : ''}`;
}

/* Stage 84 item 7 (the 2026-11-02 review): the held-out seasons' scores with
   the registered Brier column (tests/test_heldout_table.py). */

function heldOutTable(scores, names, sport){
  const rows = names.filter(([, k]) => scores[k]).map(([n, k]) => { const v = scores[k];
    return `<tr><th scope="row">${n}</th><td class="num">${Number(v.games).toLocaleString('en-US')}</td><td class="num">${v.log_loss.toFixed(4)}</td><td class="num">${v.brier.toFixed(4)}</td><td class="num">${(v.accuracy * 100).toFixed(1)}%</td></tr>`; }).join('');
  return `<div class="table-wrap"><table class="metrics-table ${sport}-table"><caption class="visually-hidden">Scores on the held-out seasons</caption>
    <thead><tr><th scope="col">Forecast</th><th scope="col" class="num">Games</th><th scope="col" class="num">Log loss</th><th scope="col" class="num">Brier</th><th scope="col" class="num">Accuracy</th></tr></thead>
    <tbody>${rows}</tbody></table></div>`;
}

/* Stage 84 items 1 and 2 (the 2026-11-02 review): the registered forward test,
   from results/<sport>/forward_<season>.json (tests/test_forward_on_page.py). */
function forwardHtml(f, sport){
  const NAMES = [['Model A', 'model_a'], ['Model B', 'model_b'], ['Market', 'market'], ['Base rate', 'base_rate']];
  const PAIRS = [['Model A against the base rate', 'model_a_minus_base_rate'], ['Model B against Model A', 'model_b_minus_model_a'], ['Model B against the market', 'model_b_minus_market']];
  const sgn = x => (x < 0 ? '&minus;' : '+') + Math.abs(x).toFixed(4);
  if (!f || !f.graded_picks) return `<p class="${sport}-lede">No saved pick has a final score yet, so the forward test has nothing to score.</p>`;
  const rows = NAMES.filter(([, k]) => f.scores[k]).map(([n, k]) => { const v = f.scores[k];
    return `<tr><th scope="row">${n}</th><td class="num">${v.games}</td><td class="num">${v.log_loss.toFixed(4)}</td><td class="num">${v.brier.toFixed(4)}</td><td class="num">${(v.accuracy * 100).toFixed(1)}%</td></tr>`; }).join('');
  const pairs = PAIRS.filter(([, k]) => f.comparisons[k]).map(([n, k]) => { const c = f.comparisons[k];
    return `<tr><th scope="row">${n}</th><td class="num">${c.games}</td><td class="num">${c.days}</td>`
      + (c.note ? `<td colspan="2">${c.note}</td>` : `<td class="num">${sgn(c.diff)}</td><td class="num">[${sgn(c.low)}, ${sgn(c.high)}]`
        + (c.few_days ? `<br><span class="forward-games">games [${sgn(c.few_days.game_low)}, ${sgn(c.few_days.game_high)}]</span>` : '') + '</td>') + '</tr>'; }).join('');
  // Stage 95 item 37: under 20 game days the day-block interval is rough, so the
  // interval that resamples single games is printed under it, and this says why.
  const few = PAIRS.map(([, k]) => f.comparisons[k]).find(c => c && c.few_days);
  const fewNote = few ? ` Only ${few.days} game days are in so far, under the ${few.few_days.min_days} that make whole-day resampling dependable, so each interval is shown with the one that resamples single games under it (&ldquo;games&rdquo;), which is narrower because it ignores how games on one day move together. The day-block interval is the one the registration uses.` : '';
  const level = (f.interval_rule.level * 100).toFixed(2);
  return `<p class="${sport}-lede">Every saved pick whose game is final, ${f.graded_picks} of them through ${dayText(f.through)}, scored as <a href="https://github.com/lifeisgreat07/NFL-Model-2/blob/main/${f.registered}">the registration</a> says. Model B and the market are scored only on the picks that had a price.${f.market_price ? ' ' + f.market_price.said : ''}</p>
    <div class="table-wrap"><table class="metrics-table ${sport}-table"><caption class="visually-hidden">The forward test's scores</caption>
    <thead><tr><th scope="col">Forecaster</th><th scope="col" class="num">Picks</th><th scope="col" class="num">Log loss</th><th scope="col" class="num">Brier</th><th scope="col" class="num">Accuracy</th></tr></thead><tbody>${rows}</tbody></table></div>
    <div class="table-wrap"><table class="metrics-table ${sport}-table"><caption class="visually-hidden">The forward test's comparisons</caption>
    <thead><tr><th scope="col">Comparison</th><th scope="col" class="num">Games</th><th scope="col" class="num">Days</th><th scope="col" class="num">Log loss difference</th><th scope="col" class="num">${level}% interval</th></tr></thead><tbody>${pairs}</tbody></table></div>
    <p class="${sport}-lede">A difference below zero means the first forecaster did better. Each interval resamples whole game days ${f.interval_rule.resamples.toLocaleString('en-US')} times, paired on the games both forecasters scored.${fewNote} The intervals are reported, not judged: the season-end decision rule is registered on its own.</p>${calibrationTable(f, sport, level)}`;
}

/* Stage 84 item 5: calibration intercept and slope for Models A and B, from
   the same file. Older files have no calibration block, and show none. */
function calibrationTable(f, sport, level){
  if (!f.calibration) return '';
  const NAMES = [['Model A', 'model_a'], ['Model B', 'model_b']];
  const fx = x => (x < 0 ? '&minus;' : '') + Math.abs(x).toFixed(2);
  const cell = v => v.value === null ? `<td colspan="2">${v.note}</td>`
    : `<td class="num">${fx(v.value)}</td><td class="num">[${fx(v.low)}, ${fx(v.high)}]</td>`;
  const rows = NAMES.filter(([, k]) => f.calibration[k]).map(([n, k]) => { const c = f.calibration[k];
    return `<tr><th scope="row">${n}</th><td class="num">${c.games}</td>`
      + (c.note ? `<td colspan="4">${c.note}</td>` : cell(c.intercept) + cell(c.slope)) + '</tr>'; }).join('');
  return `
    <div class="table-wrap"><table class="metrics-table ${sport}-table"><caption class="visually-hidden">Calibration of Models A and B</caption>
    <thead><tr><th scope="col">Calibration</th><th scope="col" class="num">Picks</th><th scope="col" class="num">Intercept</th><th scope="col" class="num">${level}% interval</th><th scope="col" class="num">Slope</th><th scope="col" class="num">${level}% interval</th></tr></thead><tbody>${rows}</tbody></table></div>
    <p class="${sport}-lede">Calibration asks whether the probabilities mean what they say. A perfectly calibrated model has an intercept of 0 and a slope of 1. An intercept above 0 means home teams won more often than the model said; a slope above 1 means its probabilities sat too close to 50%, and below 1 too far from it. They are two fits, not one: the intercept is fitted with the slope held at 1 (calibration in the large), and the slope is fitted with an intercept of its own. Intervals resample whole game days, as above, and are reported, not judged.</p>`;
}

/* Stage 85 item 3 (the 2026-11-02 review): the drift baseline's season-to-
   season spread, from experiments/<stage>/results/model_a_by_season.json.
   (tests/test_season_spread.py). */
function spreadHtml(s, sport){
  if (!s || !s.seasons) return '';
  const items = s.seasons.map(r => `${r.label} ${r.log_loss.toFixed(4)}`).join(', ');
  return `<p class="${sport}-lede">How far one season moves on its own: the same Model A, at the same settings and with the backtest&#39;s walk-forward, scored a log loss of ${items}, a range of ${s.spread.range.toFixed(4)} from the best season to the worst. The baseline pools the last two (${s.baseline.pooled_confirmation.toFixed(4)}).</p>`;
}

/* Stage 84 item 6 (the 2026-11-02 review): the daily run writes the drift
   check's result and the page never showed it. */
/* Stage 95 item 33 (audit 7, M4): the other direction a leak shows in, said
   beside the drift check, not flagged: live log loss better than the backtest
   by more than its seasons differ by, and saved picks whose own records show
   they could have seen their result. */
function leakNote(leak){
  if (!leak) return '';
  const out = [];
  if (leak.better_than_spread) out.push(` <b>Better than the backtest by more than its seasons differ.</b> Live log loss is ${leak.margin.toFixed(4)} below it, against a spread of ${leak.spread_range.toFixed(4)} between its seasons. A model doing that much better than it was tested is worth checking for a leak: a pick that could see its result.`);
  if (leak.leaked_picks) out.push(` ${leak.leaked_picks} saved pick${leak.leaked_picks === 1 ? '' : 's'} could have seen ${leak.leaked_picks === 1 ? 'its' : 'their'} result by ${leak.leaked_picks === 1 ? 'its' : 'their'} own record${leak.leaked_picks === 1 ? '' : 's'} (fitted on games of the same day, or saved or priced after the start); the registration lists them, and saved picks are never rewritten.`);
  return out.join('');
}

/* Audit 9 D15: a date in the page's own words, "Nov 15, 2026", where 2026-11-15 was printed. A date with a
   time is the day it falls on in Eastern time, as the boards' days are. Anything else is left as it is. */
function dayText(iso){
  const s = String(iso || '');
  if(!/^\d{4}-\d{2}-\d{2}/.test(s)) return s;
  const timed = s.length > 10;
  return new Date(timed ? s : s + 'T12:00:00Z').toLocaleDateString('en-US',
    {month: 'short', day: 'numeric', year: 'numeric', timeZone: timed ? 'America/New_York' : 'UTC'});
}

function driftStatus(d, rule){
  const n = x => Number(x).toLocaleString('en-US');
  const min = rule ? (rule.rule.checkpoints || [rule.rule.min_games])[0] : 100;
  if (!d || !d.games) return 'No pick has been graded yet, so the drift check has nothing to test.';
  const own = d.without_availability ? ` for the same picks, ${d.without_availability} of which were made without the injury report and are held to the backtest without it` : '';
  const now = `Model A&#39;s mean log loss over ${d.games} graded games is ${d.mean_log_loss.toFixed(4)}, against ${d.baseline.toFixed(4)} in the backtest${own}.`;
  if (d.games < min) return `${d.games} of the ${min} graded games the drift check needs before it can flag. ${now}`;
  const last = (d.looks || []).slice(-1)[0];
  const when = !last ? '' : ` Its last look was at ${n(last.games)} graded games${d.next_look ? `; the next is at ${n(d.next_look)}` : ', the season&#39;s last'}.`;
  const leak = leakNote(d.leak);
  return d.flagged ? `<b>Flagged.</b> ${now} At a registered look that was significantly above the backtest, and an issue is open.${when}${leak}` : `Not flagged. ${now}${when}${leak}`;
}

/* Stage 85 item 1 (the 2026-11-02 review): the drift check looks only at the
   registered checkpoints, at a level shared among them (tests/test_drift_looks.py). */
function driftLooks(rule){
  if (!rule || !rule.rule.checkpoints) return '';
  const r = rule.rule, cs = r.checkpoints.map(x => Number(x).toLocaleString('en-US'));
  const list = cs.length > 1 ? `${cs.slice(0, -1).join(', ')} and ${cs[cs.length - 1]}` : cs[0];
  // Open item 6 (2026-11-23): each look's figure is in driftLooksTable's table below the paragraph.
  const base = rule.baseline_by_look
    ? `log loss over a season&#39;s first that many games, the confirmation seasons pooled (each look&#39;s figure is in the table below)`
    : rule.baseline_no_availability
    ? `figure for those picks (${rule.baseline.value.toFixed(4)} for a pick made with the injury report, ${rule.baseline_no_availability.value.toFixed(4)} for one made without it)`
    : rule.baseline.value.toFixed(4);
  return `it looks only at ${list} graded games, and at each flags when the one-sided ${pct(r.per_look_level)} lower bound of Model A&#39;s log loss over the first that many, resampling whole game days, is above the backtest&#39;s ${base}. That is the one-sided ${pct(r.one_sided_level)} shared among the ${cs.length} looks, which holds the season&#39;s chance of a false flag near ${pct(1 - r.one_sided_level)}. A flag at any look stands for the season.`;
}

/* Open item 6 (audit 9 D15's last part; option B, 2026-11-23): the looks the paragraph above describes, one row
   each, with the backtest figure the look is held to (and, on the NBA, the figure without the injury report) and
   where it stands: its lower bound against the figure once it has looked, the picks still to go for the next. */
function driftLooksTable(rule, d, sport){
  if (!rule || !rule.rule.checkpoints || !rule.baseline_by_look) return '';
  const two = !!rule.baseline_no_availability_by_look;
  const done = {};
  ((d && d.looks) || []).forEach(l => { done[l.games] = l; });
  const graded = d ? d.games : 0, next = d ? d.next_look : null;
  const fig = (key, c) => Number(rule[key][String(c)]).toFixed(4);
  const rows = rule.rule.checkpoints.map(c => {
    const l = done[c];
    let where;
    if (l) {
      const held = l.baseline === undefined ? '' : ` ${l.flagged ? 'above' : 'under'} ${Number(l.baseline).toFixed(4)}`;
      where = `${l.flagged ? '<b>Flagged</b>' : 'Clear'}: ${Number(l.lower_bound).toFixed(4)}${held}`;
    } else if (c === next) {
      const left = Math.max(0, c - graded);
      where = `Next: ${left} graded pick${left === 1 ? '' : 's'} to go`;
    } else {
      where = 'Not yet';
    }
    return `<tr><th scope="row">${Number(c).toLocaleString('en-US')}</th><td class="num">${fig('baseline_by_look', c)}</td>`
      + `${two ? `<td class="num">${fig('baseline_no_availability_by_look', c)}</td>` : ''}<td>${where}</td></tr>`;
  }).join('');
  return `<div class="table-wrap"><table class="metrics-table ${sport}-table"><caption class="visually-hidden">The drift check&#39;s looks</caption>`
    + `<thead><tr><th scope="col">Look</th><th scope="col" class="num">Bar</th>${two ? '<th scope="col" class="num">Bar, no report</th>' : ''}<th scope="col">Result</th></tr></thead>`
    + `<tbody>${rows}</tbody></table></div>`
    + (two ? `<p class="${sport}-lede">A pick made without the injury report is held to the bar without it; a look&#39;s bar is the mean of its picks&#39; own bars.</p>` : '');
}

/* A row's last word, and on a row that src/core/scores.js watches, the word it puts in its place once ESPN has the
   game: Live or Grading for a saved pick, No pick for a game without one (audit 9 D2). */
function resultCell(marked, p, r){
  if(!marked) return r.text;
  return `<span class="score-off">${r.text}</span><span class="score-on" data-score-slot="${p ? 'result' : 'unpicked'}"></span>`;
}

function setMoreSheetOpen(open){
  const sheet = document.getElementById('bnav-more-sheet');
  if(!sheet) return;
  sheet.classList.toggle('open', open);
  sheet.inert = !open;
}

/* Audit 9 D10: the Model Lab's interval glyph, moved here from nba.js so the NHL's questions are drawn as
   the NBA's and the NFL's are (tests/test_nba_lab_glyph.py holds it to the NFL's Python original). */
/* Stage 79 item 51 (the 2026-10-13 audit's B4): the NBA's decisions read as
   the NFL Model Lab's do, a neutral pill, and each interval is drawn against
   zero with the NFL's glyph (generate_dashboard.interval_glyph, Stage 18):
   one frame per row with zero at its centre, the interval and its ends, and
   a dot at the difference, on the row's own scale. */
function plainSigned(x){
  let places = 4;
  while(places < 8 && x !== 0 && Number(Math.abs(x).toFixed(places)) === 0) places++;
  return `${x < 0 ? '−' : '+'}${Math.abs(x).toFixed(places)}`;
}
function intervalGlyph(d, lo, hi){
  const width = 96, height = 14, pad = 5, mid = height / 2;
  const span = Math.max(Math.abs(lo), Math.abs(hi), Math.abs(d)) || 1;
  const x = v => Math.round((pad + (v + span) / (2 * span) * (width - 2 * pad)) * 10) / 10;
  const label = `${plainSigned(d)}, interval ${plainSigned(lo)} to ${plainSigned(hi)}, ${lo <= 0 && 0 <= hi ? 'includes zero' : 'excludes zero'}`;
  return `<svg class="lab-ci" role="img" aria-label="${label}" viewBox="0 0 ${width} ${height}" width="${width}" height="${height}">`
    + `<rect class="lab-ci-frame" x="0.5" y="0.5" width="${width - 1}" height="${height - 1}" rx="3"/>`
    + `<line class="lab-ci-zero" x1="${x(0)}" y1="0" x2="${x(0)}" y2="${height}"/>`
    + `<line class="lab-ci-range" x1="${x(lo)}" y1="${mid}" x2="${x(hi)}" y2="${mid}"/>`
    + `<line class="lab-ci-range" x1="${x(lo)}" y1="${mid - 4}" x2="${x(lo)}" y2="${mid + 4}"/>`
    + `<line class="lab-ci-range" x1="${x(hi)}" y1="${mid - 4}" x2="${x(hi)}" y2="${mid + 4}"/>`
    + `<circle class="lab-ci-point" cx="${x(d)}" cy="${mid}" r="3"/></svg>`;
}

/* Stage 119 items 63 and 67 (Mark chose the recommended options, A and B, on
   2026-12-14). Both read the season's graded picks: the pick's own side and
   the chance its model gave that side (each sport's pickChance), and whether
   it was right. A cancelled game is never counted. */
function gradedPool(picks, games, chance){
  const byId = Object.fromEntries(games.map(g => [g.id, g]));
  return Object.entries(picks || {}).filter(([id, p]) => byId[id] && (p.result === 'correct' || p.result === 'wrong'))
    .map(([id, p]) => ({id, c: chance(p, byId[id]), right: p.result === 'correct'}));
}
/* Item 63, option A: the season's record in one line under the board's header. */
function seasonRecordHtml(pool){
  if(!pool.length) return '';
  const w = pool.filter(x => x.right).length;
  return `<div class="board-record"><span>This season: <b>${w}&ndash;${pool.length - w}</b> on graded picks (${Math.round(100 * w / pool.length)}%)</span><a href="#accuracy">Every pick &rarr;</a></div>`;
}
/* The Wilson score interval: where a rate of k in n plausibly sits (95%). */
function wilson(k, n){
  const z = 1.96, p = k / n, d = 1 + z * z / n;
  const centre = (p + z * z / (2 * n)) / d, half = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d;
  return [Math.max(0, centre - half), Math.min(1, centre + half)];
}
const LIKE_STEP = 0.05, LIKE_TOP = 0.7, LIKE_MIN = 10;
/* The five-point band a chance falls in; 70% and up is one band (the
   calibration table's bins). */
function likeBin(c){
  if(c >= LIKE_TOP) return [LIKE_TOP, 1.01];
  const lo = Math.floor(c * 20 + 1e-9) / 20;
  return [lo, lo + LIKE_STEP];
}
/* Item 67, option B: how this season's other graded picks at the same chance
   did, with the range their rate plausibly sits in. From the graded record
   only, so it needs no model change and narrows as the season goes on. */
function likeThisHtml(c, pool, id){
  const [lo, hi] = likeBin(c);
  const same = pool.filter(x => x.id !== id && x.c >= lo && x.c < hi);
  const label = hi > 1 ? `${Math.round(lo * 100)}% or more` : `${Math.round(lo * 100)}&ndash;${Math.round(hi * 100)}%`;
  const n = same.length;
  if(n < LIKE_MIN) return `<div class="like-this"><p>${n} other graded pick${n === 1 ? '' : 's'} at ${label} this season: too few yet to say how picks like this do.</p></div>`;
  const k = same.filter(x => x.right).length, [a, b] = wilson(k, n);
  const A = Math.round(a * 100), B = Math.round(b * 100);
  return `<div class="like-this">
      <div class="like-bar" role="img" aria-label="Picks at ${label.replace('&ndash;', ' to ')} won ${Math.round(100 * k / n)}%, plausibly ${A} to ${B}%; this pick ${Math.round(c * 100)}%"><span class="like-band" style="left:${A}%; width:${B - A}%"></span><span class="like-mark" style="left:${Math.round(c * 100)}%"></span></div>
      <div class="like-scale" aria-hidden="true"><span>0%</span><span>50%</span><span>100%</span></div>
      <p>Picks the model gave ${label} this season won <b>${Math.round(100 * k / n)}%</b> of the time (${k} of ${n}); the band, <b>${A}&ndash;${B}%</b>, is where that rate plausibly sits (95%).</p>
    </div>`;
}

/* Stage 119 item 61: why the lead model gave the chance it did. The saved
   pick carries its starting point (the model's log-odds for two average
   teams, which is home ice or home court) and one term per feature
   (src/core/pick_parts.py); they add up to the pick. Each row says which
   way its reason pushed and what that reason alone would make the chance,
   which is how a reader weighs one reason, and the note under them says
   those do not add up. `label` names a feature; `homeWord` is "home ice"
   or "home court". */
function partsHtml(parts, g, label, homeWord){
  if(!parts || !parts.terms || !isFinite(parts.base)) return '';
  const chance = z => 100 / (1 + Math.exp(-z));
  const rows = Object.entries(parts.terms).filter(([, t]) => isFinite(t))
    .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]) || (a[0] < b[0] ? -1 : 1));
  if(!rows.length) return '';
  const widest = Math.max(...rows.map(([, t]) => Math.abs(t)), 0.05);
  const base = chance(parts.base);
  const total = chance(parts.base + rows.reduce((s, [, t]) => s + t, 0));
  const forTeam = (pHome) => pHome >= 50 ? `${escapeHtml(g.home)} ${Math.round(pHome)}%` : `${escapeHtml(g.away)} ${Math.round(100 - pHome)}%`;
  const row = ([k, t]) => {
    const toward = Math.abs(t) < 0.005 ? 'neither side' : (t > 0 ? escapeHtml(g.home) : escapeHtml(g.away));
    const w = Math.round(50 * Math.abs(t) / widest);
    return `<li class="parts-row"><span class="parts-label">${escapeHtml(label(k))}</span>`
      + `<span class="parts-bar" aria-hidden="true"><span class="parts-fill ${t >= 0 ? 'home' : 'away'}" style="width:${w}%"></span></span>`
      + `<span class="parts-text">toward ${toward}; alone, ${forTeam(chance(parts.base + t))}</span></li>`;
  };
  return `<details class="pick-parts"><summary>Why ${forTeam(total)}</summary>
    <p class="parts-start">Starting point, ${escapeHtml(homeWord)} and two average teams: ${forTeam(base)}.</p>
    <ul class="parts-list">${rows.map(row).join('')}</ul>
    <p class="parts-note">Biggest reason first. Together they make ${forTeam(total)}; each "alone" figure is that reason by itself from the starting point, so those do not add up.</p>
  </details>`;
}
