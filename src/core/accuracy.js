/* Season accuracy for the NHL's and NBA's pages (Stage 79 item 46, the
   2026-10-13 UI/UX audit's L5 and B4). The NHL's Accuracy was a table and
   the NBA's Checking the AI's work prose only, where the NFL's Season
   Accuracy draws a race, a trend and a calibration diagram. One component
   draws all three for both sports, in the NFL's look: the race is the NFL
   scoreboard's markup (its classes, so the shared stylesheet styles it),
   and the two SVGs follow its charts' conventions. Each sport passes the
   graded games it builds from its own saved picks:

     {day, a, b, m, home, c, right}

   a, b and m are Model A's, Model B's and the market's chance that the home
   side wins (null when that forecast had none), home whether the home side
   won, c the chance the pick gave the side it picked, and right whether the
   pick was. With nothing graded each chart draws its frame and says inside
   it why it is empty, rather than leaving a sentence where a chart will be.
   Included ahead of each sport's script, after routes.js. */
const ACC_SERIES = [
  {key: 'm', name: 'Market', subject: 'The betting market', series: 'var(--series-c)', shape: 'tri'},
  {key: 'b', name: 'Model B', subject: 'Model B', series: 'var(--series-b)', shape: 'sq'},
  {key: 'a', name: 'Model A', subject: 'Model A', series: 'var(--series-a)', shape: 'dot'},
];
/* Whether a forecast picked a side in a game: it had a number, and not 50%. */
function accCalled(g, key){ return g[key] !== null && g[key] !== undefined && g[key] !== 0.5; }
/* The games all three called. Mark found (2026-10-15) the NHL's race
   scoring Model A on 53 games, Model B on 48 and the market on 47 (no
   market price when five picks were saved, one even market), and its
   headline naming the lowest rate the leader. The race and the trend
   compare the three on these games alone. */
function accShared(games){ return games.filter(g => ACC_SERIES.every(s => accCalled(g, s.key))); }
/* A forecast's record: the games it picked a side in (50% exactly picks
   none) and how many of those its side won. */
function accRecord(games, key){
  const decided = games.filter(g => accCalled(g, key));
  const correct = decided.filter(g => (g[key] > 0.5) === g.home).length;
  return {correct, n: decided.length, pct: decided.length ? correct / decided.length * 100 : null};
}
/* The NFL scoreboard's sentence (scoreboardVerdict), for three forecasts. */
function accVerdict(rows){
  if(rows.every(r => r.n === 0)) return 'Nothing is graded yet.';
  const sorted = [...rows].sort((a, b) => b.correct - a.correct);
  const top = sorted[0], gap = top.correct - sorted[1].correct;
  // Records over different games are ranked by their rate, never their count.
  if(!rows.every(r => r.n === rows[0].n)){
    const best = rows.filter(r => r.n).sort((a, b) => b.pct - a.pct)[0];
    return `${best.subject} has the best rate so far.`;
  }
  if(gap > 0) return `${top.subject} leads by ${gap} game${gap === 1 ? '' : 's'}.`;
  const level = sorted.filter(r => r.correct === top.correct);
  if(level.length === rows.length) return 'All three are level so far.';
  return `${level.map((r, i) => i === 0 ? r.subject : r.subject.replace(/^The /, 'the ')).join(' and ')} are level at the top.`;
}
/* What the race leaves out, and how each forecast did on it. */
function accLeftOut(games, shared){
  const out = games.length - shared.length;
  if(!out) return '';
  const each = ACC_SERIES.map(s => ({s, ...accRecord(games.filter(g => !shared.includes(g)), s.key)})).filter(r => r.n);
  const said = each.map(r => `${r.s.name} ${r.correct} of ${r.n} right`).join(', ');
  return `<div class="scoreboard-note">${out} more graded game${out === 1 ? ' is' : 's are'} left out, because a forecast had no number for ${out === 1 ? 'it' : 'them'} or called ${out === 1 ? 'it' : 'them'} 50-50.${said ? ` On ${out === 1 ? 'it' : 'those'}: ${said}.` : ''}</div>`;
}
function accRaceHtml(games){
  const shared = accShared(games);
  const rows = ACC_SERIES.map(s => ({...s, ...accRecord(shared, s.key)}));
  const race = [...rows].sort((a, b) => b.correct - a.correct);
  const row = r => `<div class="score-row">
      <div class="score-name"><span class="score-mark ${r.shape}" style="--series:${r.series}" aria-hidden="true"></span>${r.name}</div>
      <div class="score-track" aria-hidden="true"><div class="score-fill" style="--series:${r.series}; width:${r.pct ?? 0}%"></div><div class="score-coin"></div></div>
      <div class="score-figure"><span class="score-pct">${r.pct === null ? '&ndash;' : `${r.pct.toFixed(1)}%`}</span><span class="score-count">${r.correct} of ${r.n}</span></div>
    </div>`;
  return `<div class="scoreboard" role="region" aria-label="Season scoreboard">
    <div class="scoreboard-eyebrow">Picked the winner &middot; the ${shared.length} game${shared.length === 1 ? '' : 's'} all three called</div>
    <div class="scoreboard-verdict">${accVerdict(rows)}</div>
    ${race.map(row).join('')}
    <div class="score-axis" aria-hidden="true"><span></span><div class="score-axis-track"><span class="coin">50% &middot; a coin flip</span><span class="full">100%</span></div><span></span></div>
    ${accLeftOut(games, shared)}
  </div>`;
}
/* The chart frame's size: the NFL's, narrower on a phone. Its text, grid,
   reference line and whiskers take the NFL's one chart style (styles.css,
   Stage 79 item 45): no text under 11 px, the audit's V3. */
function accFrame(){
  const phone = !!(window.matchMedia && window.matchMedia('(max-width:640px)').matches);
  return phone ? {W: 300, H: 230, padL: 40, padR: 16, padT: 14, padB: 36}
               : {W: 680, H: 230, padL: 44, padR: 24, padT: 14, padB: 36};
}
function accEmpty(f, text){
  return `<text class="acc-empty chart-title" x="${(f.W + f.padL - f.padR) / 2}" y="${(f.H - f.padB + f.padT) / 2}" text-anchor="middle">${text}</text>`;
}
/* Running accuracy by day, one line per forecast, ending in its marker. */
function accTrendHtml(all){
  const games = accShared(all);
  const f = accFrame();
  const days = [...new Set(games.map(g => g.day))].sort();
  const x = i => days.length <= 1 ? f.padL : f.padL + i / (days.length - 1) * (f.W - f.padL - f.padR);
  const y = v => f.padT + (1 - v / 100) * (f.H - f.padT - f.padB);
  const grid = [0, 25, 50, 75, 100].map(v => `<line class="${v === 50 ? 'chart-ref' : 'chart-grid'}" x1="${f.padL}" y1="${y(v).toFixed(1)}" x2="${f.W - f.padR}" y2="${y(v).toFixed(1)}"/>`
    + `<text x="${f.padL - 6}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${v}%</text>`).join('');
  let body;
  if(days.length < 2){
    body = accEmpty(f, days.length ? 'The trend starts once two days are graded.' : 'Nothing is graded yet.');
  }else{
    body = ACC_SERIES.map(s => {
      const pts = days.map((d, i) => ({i, ...accRecord(games.filter(g => g.day <= d), s.key)})).filter(p => p.pct !== null);
      if(pts.length < 2) return '';
      const path = pts.map((p, k) => `${k ? 'L' : 'M'}${x(p.i).toFixed(1)},${y(p.pct).toFixed(1)}`).join(' ');
      const last = pts[pts.length - 1];
      return `<path d="${path}" fill="none" stroke="${s.series}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>`
        + accMarker(s.shape, x(last.i), y(last.pct), s.series);
    }).join('');
  }
  return `<div class="method-block acc-chart">
    <h3>Running accuracy</h3>
    <p>Each forecast's share of its picks that won on the games all three called, counted from the first graded day to each day since.</p>
    ${accLegend()}
    <svg class="chart" viewBox="0 0 ${f.W} ${f.H}" style="width:100%; height:auto; max-width:${f.W}px;" role="img" aria-label="Line chart of running accuracy by day for the market, Model B and Model A.${days.length < 2 ? ' Not enough is graded to draw it yet.' : ''}">${grid}${body}</svg>
  </div>`;
}
function accMarker(shape, cx, cy, colour){
  const r = 6;  // 12 across, the chart style's series shape
  if(shape === 'sq') return `<rect x="${(cx - r).toFixed(1)}" y="${(cy - r).toFixed(1)}" width="${2 * r}" height="${2 * r}" fill="${colour}" stroke="var(--surface)" stroke-width="2"/>`;
  if(shape === 'tri') return `<path d="M${cx.toFixed(1)},${(cy - r - 1).toFixed(1)} L${(cx + r + 1).toFixed(1)},${(cy + r).toFixed(1)} L${(cx - r - 1).toFixed(1)},${(cy + r).toFixed(1)} Z" fill="${colour}" stroke="var(--surface)" stroke-width="2"/>`;
  return `<circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${r}" fill="${colour}" stroke="var(--surface)" stroke-width="2"/>`;
}
function accLegend(){
  return `<div class="acc-legend">${ACC_SERIES.map(s => `<span><span class="score-mark ${s.shape}" style="--series:${s.series}" aria-hidden="true"></span>${s.name}</span>`).join('')}</div>`;
}
/* A Wilson interval for k right of n, at 95%: the NFL's reliability diagram
   draws one on every point (Stage 19), because a bin of a few picks says
   little and its interval shows how little. */
function accWilson(k, n){
  if(!n) return [0, 1];
  const z = 1.96, p = k / n, d = 1 + z * z / n;
  const mid = (p + z * z / (2 * n)) / d, half = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d;
  return [Math.max(0, mid - half), Math.min(1, mid + half)];
}
/* A 95% interval, drawn as the NFL's reliability diagram draws one. */
function accWhisker(cx, top, bottom){
  const cap = y => `<line class="chart-whisker" x1="${(cx - 3.5).toFixed(1)}" y1="${y.toFixed(1)}" x2="${(cx + 3.5).toFixed(1)}" y2="${y.toFixed(1)}" stroke="var(--text-2)"/>`;
  return `<line class="chart-whisker" x1="${cx.toFixed(1)}" y1="${top.toFixed(1)}" x2="${cx.toFixed(1)}" y2="${bottom.toFixed(1)}" stroke="var(--text-2)"/>${cap(top)}${cap(bottom)}`;
}
const ACC_BINS = [[0.5, 0.55], [0.55, 0.6], [0.6, 0.65], [0.65, 0.7], [0.7, 1.01]];
/* How sure each pick was, against how often picks that sure came true, with
   the line a well-calibrated forecast would sit on. A pick is Model B's or
   Model A's, so its dot is in the text colour, not either model's. */
function accDiagramHtml(games){
  const f = accFrame();
  const lo = 50, hi = 100;
  const x = v => f.padL + (v - lo) / (hi - lo) * (f.W - f.padL - f.padR);
  const y = v => f.padT + (1 - v / 100) * (f.H - f.padT - f.padB);
  const ticks = [50, 60, 70, 80, 90, 100];
  const axes = ticks.map(v => `<line class="chart-grid" x1="${x(v).toFixed(1)}" y1="${f.padT}" x2="${x(v).toFixed(1)}" y2="${f.H - f.padB}"/>`
      + `<text x="${x(v).toFixed(1)}" y="${f.H - f.padB + 20}" text-anchor="middle">${v}%</text>`).join('')
    + [0, 50, 100].map(v => `<text x="${f.padL - 6}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${v}%</text>`).join('')
    + `<line class="chart-ref" x1="${x(50).toFixed(1)}" y1="${y(50).toFixed(1)}" x2="${x(100).toFixed(1)}" y2="${y(100).toFixed(1)}"/>`;
  const bins = ACC_BINS.map(([a, b]) => {
    const inBin = games.filter(g => g.c >= a && g.c < b);
    const n = inBin.length, k = inBin.filter(g => g.right).length;
    return n ? {n, k, said: inBin.reduce((t, g) => t + g.c, 0) / n * 100, rate: k / n * 100, ci: accWilson(k, n)} : null;
  }).filter(Boolean);
  const body = !games.length ? accEmpty(f, 'Nothing is graded yet.')
    : bins.map(p => accWhisker(x(p.said), y(p.ci[1] * 100), y(p.ci[0] * 100))
      + `<circle cx="${x(p.said).toFixed(1)}" cy="${y(p.rate).toFixed(1)}" r="6" fill="var(--text)" stroke="var(--surface)" stroke-width="2"><title>Said ${p.said.toFixed(1)}%, right ${p.rate.toFixed(1)}% over ${p.n} pick${p.n === 1 ? '' : 's'} (95% interval ${Math.round(p.ci[0] * 100)}% to ${Math.round(p.ci[1] * 100)}%)</title></circle>`).join('');
  const thin = games.length && games.length < 30 * ACC_BINS.length;
  return `<div class="method-block acc-chart">
    <h3>How sure, and how often right</h3>
    <p>Each dot is the graded picks made at about one level of sureness: how sure they were, across, and how often they came true, up. A well-calibrated forecast sits on the dashed line; the bar through each dot is its 95% interval.${thin ? ` With ${games.length} graded, every interval is wide: a dot means little under 30 picks.` : ''}</p>
    <svg class="chart" viewBox="0 0 ${f.W} ${f.H}" style="width:100%; height:auto; max-width:${f.W}px;" role="img" aria-label="Calibration diagram of the graded picks: how sure each was against how often picks that sure came true.${games.length ? '' : ' Nothing is graded yet.'}">${axes}${body}</svg>
  </div>`;
}
/* Stage 80 item 59 (the 2026-10-13 audit's F16): a graded day's summary,
   at the top of its board, as the NFL's week has: "Model B 3–1 · Model A
   2–2 · Market 3–1", and while the day is still being played, how many of
   its games are in. `games` is the day's graded picks, as above; `total`
   the day's games. */
function accSummaryHtml(games, total){
  if(!games.length) return '';
  const parts = ['b', 'a', 'm'].map(key => {
    const s = ACC_SERIES.find(x => x.key === key), r = accRecord(games, key);
    return `<span>${s.name} <b>${r.correct}–${r.n - r.correct}</b></span>`;
  });
  const of = total > games.length ? ` <span class="slate-of">${games.length} of ${total} graded</span>` : '';
  // Audit 9 D13: each forecaster's record is over the games it called, so it is said to be by forecaster.
  return `<p class="slate-summary"><span class="slate-by">By forecaster:</span> ${parts.join(' · ')}${of}</p>`;
}
function accuracyHtml(games){
  return accRaceHtml(games) + accTrendHtml(games) + accDiagramHtml(games);
}
/* Stage 114: closing line value, from results/<sport>/clv_<season>.json (src/core/closing.py). Whether the
   market moved toward each pick between the price it was saved at and the game's closing price, and the
   three forecasts' log loss on the same games. Nothing until a pick has a closing price. */
function clvHtml(c, sport){
  if(!c || !c.picks_with_close) return '';
  const n = c.picks_with_close, pts = c.mean_clv_points;
  const signed = pts === null ? '–' : `${pts > 0 ? '+' : pts < 0 ? '&minus;' : ''}${Math.abs(pts).toFixed(2)}`;
  const ll = c.log_loss || {}, f = v => (v === null || v === undefined) ? '–' : v.toFixed(4);
  const table = c.graded_with_close ? `<div class="table-wrap"><table class="metrics-table"><caption class="visually-hidden">Log loss on the games with a closing price</caption>
    <thead><tr><th scope="col">Forecast</th><th scope="col" class="num">Log loss (lower is better)</th></tr></thead>
    <tbody><tr><th scope="row">The pick&#39;s model</th><td class="num">${f(ll.model)}</td></tr>
    <tr><th scope="row">The market when the pick was saved</th><td class="num">${f(ll.lock_price)}</td></tr>
    <tr><th scope="row">The market at the close</th><td class="num">${f(ll.closing_price)}</td></tr></tbody></table></div>` : '';
  return `<h2 class="section-title">Did the market move toward the picks?</h2>
    <p class="${sport}-lede">Between the moment a pick was saved and the start, the market moved toward the picked side <b>${c.toward_model}</b> times, away from it <b>${c.against_model}</b>, and not at all <b>${c.no_move}</b>, over ${n} pick${n === 1 ? '' : 's'} with a closing price. On average it moved <b>${signed}</b> points of chance toward the picks. A market that keeps moving the model&#39;s way is the sign of a forecaster seeing something early; it is a measure of the forecasts, never a bet.${c.graded_with_close ? ` On the ${c.graded_with_close} of these games already graded, the three forecasts scored as below; the closing price is the strongest forecast there is.` : ''}</p>
    ${table}`;
}
/* Stage 120 item 59: "if you had followed the picks", for education only. One
   unit on each graded pick that had a price, at the price saved with the pick
   (American odds: +150 pays 1.5 units, -150 pays 100/150), a winning pick adds
   its payout and a losing one takes the unit. Arithmetic on the record, never
   advice: the prices carry the bookmaker's margin, and the page says so. */
function flatStake(graded){
  let n = 0, won = 0, net = 0;
  for(const {g, p} of graded || []){
    const m = p && p.market;
    if(!m || !p.pick || (p.result !== 'correct' && p.result !== 'wrong')) continue;
    const price = Number(p.pick === g.home ? m.hp : m.ap);
    if(!isFinite(price) || Math.abs(price) < 100) continue;
    n += 1;
    if(p.result === 'correct'){ won += 1; net += price > 0 ? price / 100 : 100 / -price; }
    else net -= 1;
  }
  return {n, won, net};
}
function flatStakeHtml(graded, sport){
  const {n, won, net} = flatStake(graded);
  if(!n) return '';
  const signed = `${net > 0 ? '+' : net < 0 ? '&minus;' : ''}${Math.abs(net).toFixed(2)}`;
  return `<h2 class="section-title">If you had followed the picks</h2>
    <p class="${sport}-lede">One unit on each of the <b>${n}</b> graded pick${n === 1 ? '' : 's'} that had a price, at the price saved with the pick: <b>${won}</b> won, and the net is <b>${signed} units</b> (${net < 0 ? '&minus;' : net > 0 ? '+' : ''}${Math.abs(100 * net / n).toFixed(1)}% of the ${n} staked). For education only: it is arithmetic on the record above, the prices include the bookmaker's margin, a sample this size swings either way, and nothing on this page is advice to bet.</p>`;
}
