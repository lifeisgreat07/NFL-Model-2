// The Operations page (Stage 116, option A). The build hands over dates; how
// current each sport is gets worked out here against the visitor's own clock,
// so a page that has not been rebuilt does not go on saying "fresh".
const OPS = JSON.parse(document.getElementById('ops-data').textContent);
const NOW = Date.now();
const HOUR = 3600 * 1000;
const DAY = 24 * HOUR;
const SHOWN_LABEL = {nfl: 'NFL', nhl: 'NHL', nba: 'NBA'};

function esc(s){ return String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }
function when(t){ return new Date(t).toLocaleString([], {weekday:'short', month:'short', day:'numeric', hour:'numeric', minute:'2-digit'}); }
function ago(ms){
  if(ms < HOUR) return Math.max(1, Math.round(ms / 60000)) + ' min';
  if(ms < 2 * DAY) return Math.round(ms / HOUR) + ' h';
  return Math.round(ms / DAY) + ' days';
}
/* A schedule's day is a US Eastern date: today's date there, for counting how far behind it is. */
function easternToday(){
  const p = new Intl.DateTimeFormat('en-CA', {timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit'}).format(new Date(NOW));
  return Date.parse(p + 'T00:00:00Z');
}
function daysBehind(day){ return day ? Math.round((easternToday() - Date.parse(day + 'T00:00:00Z')) / DAY) : null; }

/* A day sport is quiet with no game in the last three days and none in the
   next three (between seasons, the All-Star break); otherwise its schedule's
   day may lag today by one (last night's slate), is late at two and stale after. */
function daySportState(f){
  const last = f.last_game_utc ? NOW - Date.parse(f.last_game_utc) : Infinity;
  const next = f.next_game_utc ? Date.parse(f.next_game_utc) - NOW : Infinity;
  if(last > 3 * DAY && next > 3 * DAY) return ['quiet', 'No games now'];
  const behind = daysBehind(f.as_of);
  if(behind === null) return ['bad', 'No schedule'];
  if(behind <= 1) return ['ok', 'Fresh'];
  if(behind === 2) return ['late', '2 days behind'];
  return ['bad', behind + ' days behind'];
}
/* The NFL locks a week at a time: its newest week should have a kickoff ahead,
   or have finished within nine days (Tuesday's run locks the next one), and
   grading should be no more than one week behind it. */
function nflState(f){
  const lastKick = f.last_kickoff_utc ? Date.parse(f.last_kickoff_utc) : null;
  if(lastKick !== null && NOW - lastKick > 30 * DAY) return ['quiet', 'Between seasons'];
  if(lastKick !== null && NOW - lastKick > 9 * DAY) return ['bad', 'No week locked since week ' + f.locked_week];
  if(f.graded_week !== null && f.graded_week < f.locked_week - 1 && lastKick !== null && NOW - lastKick > 3 * DAY)
    return ['late', 'Grading behind'];
  return ['ok', 'Fresh'];
}
function tile(code, f){
  const name = SHOWN_LABEL[code];
  if(!f || !f.built) return `<div class="ops-tile"><h3>${name}<span class="ops-state ops-quiet">Not built</span></h3><p>No data for this sport in this build.</p></div>`;
  const [cls, word] = code === 'nfl' ? nflState(f) : daySportState(f);
  const lines = code === 'nfl'
    ? [`Week ${f.locked_week} locked` + (f.first_kickoff_utc ? `, kickoff ${when(f.first_kickoff_utc)}` : ''),
       f.graded_week ? `Graded through week ${f.graded_week}` : 'No week graded yet']
    : [f.saved_utc ? `Newest pick saved ${ago(NOW - Date.parse(f.saved_utc))} ago` : 'No pick saved yet',
       `Schedule and ratings as of ${f.as_of || 'never'}`,
       f.graded_through ? `Graded through ${f.graded_through}` : 'Nothing graded yet'];
  return `<div class="ops-tile" data-sport="${code}" data-state="${cls}"><h3>${name}<span class="ops-state ops-${cls}">${esc(word)}</span></h3>${lines.map(l => `<p>${esc(l)}</p>`).join('')}</div>`;
}
function bar(r){
  const c = r.conclusion === 'success' ? 'success' : (['failure', 'timed_out', 'startup_failure'].includes(r.conclusion) ? 'failure' : 'other');
  const label = `${r.started_utc ? when(r.started_utc) : 'not started'}: ${r.conclusion || 'still running'}`;
  return `<li><a class="r-${c}" href="${esc(r.url || '#')}" title="${esc(label)}" aria-label="${esc(label)}"></a></li>`;
}
function runs(){
  const box = document.getElementById('ops-runs'), note = document.getElementById('ops-runs-note');
  if(!OPS.runs){ note.textContent = "The runs were not read for this build; GitHub's Actions page has them."; return; }
  note.textContent = `Each job's last ${14} runs, oldest on the left. Green passed, red failed, grey was cancelled, skipped or still running. Read ${when(OPS.runs.read_utc)}.`;
  box.innerHTML = Object.entries(OPS.runs.by_workflow).filter(([, rs]) => rs.length).map(([name, rs]) => {
    const newest = rs[0];
    const last = newest.started_utc ? `${newest.conclusion || 'running'}, ${ago(NOW - Date.parse(newest.started_utc))} ago` : '';
    return `<div class="ops-run"><span class="ops-run-name">${esc(name)}</span><ul class="ops-bars">${rs.slice().reverse().map(bar).join('')}</ul><span class="ops-run-last">${esc(last)}</span></div>`;
  }).join('');
}
function incidents(){
  const box = document.getElementById('ops-inc'), note = document.getElementById('ops-inc-note');
  const inc = OPS.incidents;
  if(!inc){ note.textContent = 'The alerts were not read for this build; the issues page on GitHub has them.'; return; }
  const open = inc.alerts.filter(a => !a.closed_utc).length;
  note.textContent = `${inc.alerts.length} alerts in the last ${inc.days} days, ${open} still open. Each was raised by a job, by itself, when something went wrong.`;
  if(!inc.alerts.length) return;
  box.innerHTML = `<table><thead><tr><th>Alert</th><th>Opened</th><th>Closed</th></tr></thead><tbody>${inc.alerts.map(a => {
    const shut = a.closed_utc ? `${when(a.closed_utc)} (after ${ago(Date.parse(a.closed_utc) - Date.parse(a.opened_utc))})` : 'Open';
    return `<tr><td><a href="${esc(a.url)}">${esc(a.title)}</a></td><td>${esc(when(a.opened_utc))}</td><td>${esc(shut)}</td></tr>`;
  }).join('')}</tbody></table>`;
}
document.getElementById('ops-fresh').innerHTML = ['nfl', 'nhl', 'nba'].map(s => tile(s, OPS.fresh[s])).join('');
runs();
incidents();
document.getElementById('ops-updated').textContent = `Page built ${when(OPS.built_utc)}. Times are shown in your time zone.`;
