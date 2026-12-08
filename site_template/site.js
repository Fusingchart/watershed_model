// Renders window.SITE_DATA (written by build_site.py). No requests: works from file:// and any static host.
const D = window.SITE_DATA;
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const T = Object.fromEntries(D.targets.map(t => [t.id, t]));
const KEY = D.targets.map(t => t.id);
const SITES = Object.fromEntries(D.sites.map(s => [s.id, s]));
const FC = {};
for (const r of D.forecasts) (FC[r.site] ??= {})[r.target] = r;
const SOURCE = {bacteria:'Bacteria survey', chemistry:'Chemistry survey'};
const charts = [];
const TR = {}, TS = D.trend_summary;
for (const r of D.trends) (TR[r.site] ??= {})[r.measurement] = r;
let trendCharts = null;

const name = id => SITES[id]?.name || 'Unnamed site';
const label = t => T[t]?.label ?? D.limits[t]?.label ?? t;
const unit = t => T[t]?.unit ? ` ${T[t].unit}` : '';
const plural = (n, word) => `${n.toLocaleString()} ${word}${n === 1 ? '' : 's'}`;
const shift = (d, days) => new Date(Date.parse(d) + days*864e5).toISOString().slice(0, 10);
const longDate = d => d ? new Date(d + 'T00:00:00Z').toLocaleDateString('en-US', {year:'numeric', month:'long', day:'numeric', timeZone:'UTC'}) : '–';
function fmt(v, t){
  if (v == null) return '–';
  const whole = t === 'ecoli' || Math.abs(v) >= 100;
  return whole ? Math.round(v).toLocaleString() : v.toFixed(t === 'ph' ? 2 : 1);
}
// Limit texts come from app.limit_check without units ("below the 8 limit").
const why = r => { const s = (r.text || '').replace(/the (\S+) limit/, (_, v) => `the ${v}${unit(r.target)} limit`); return r.level === 'red' ? `Forecast is ${s}` : sentence(s); };
const range = (r, t) => r.low == null ? '' : `${fmt(r.low, t)}–${fmt(r.high, t)}`;
const siteCell = id => `<td>${esc(name(id))}<small>${esc(id)}</small></td>`;
const past = (t, v) => { const l = D.limits[t]; return !!l && v != null && ((l.min != null && v < l.min) || (l.max != null && v > l.max)); };
const sentence = s => s ? s[0].toUpperCase() + s.slice(1) : '';
const levelOf = id => { const l = KEY.map(t => FC[id]?.[t]?.level); return l.includes('red') ? 'red' : l.includes('yellow') ? 'yellow' : ''; };

function table(el, head, rows, empty){
  $(el).innerHTML = `<thead><tr>${head}</tr></thead><tbody>${rows.join('') || `<tr><td colspan="99" class="empty">${esc(empty)}</td></tr>`}</tbody>`;
}

// This week
function renderFreshness(){
  const el = $('freshness'), forecastable = Object.keys(FC).filter(s => KEY.some(t => FC[s][t].ok)).length;
  el.classList.toggle('warn', D.all_stale);
  if (!D.newest) { el.innerHTML = `No readings on or before ${longDate(D.as_of)}.`; return; }
  let more = D.all_stale
    ? `Forecasts need a sample from the last ${D.max_age_days} days, so none of the ${D.sites.length} sites can be forecast for visits on ${longDate(D.visit)}. A newer data export is needed.`
    : `${plural(forecastable, 'site')} can be forecast for visits on ${longDate(D.visit)}.`;
  if (!D.all_stale && D.stale_sites) more += ` Forecasts need a sample from the last ${D.max_age_days} days, so ${plural(D.stale_sites, 'site')} cannot be forecast.`;
  el.innerHTML = `Newest sample: ${longDate(D.newest)}, ${plural(D.newest_age, 'day')} old.<small>${esc(more)}</small>`;
}

function renderPriorities(){
  const names = KEY.map(t => /^[A-Z][a-z]/.test(label(t)) ? label(t).toLowerCase() : label(t));
  $('prio-rules').textContent = `A site is listed if (a) its ${names.slice(0, -1).join(', ')} or ${names.at(-1)} forecast for ${longDate(D.visit)} is red or yellow, ` +
    `or (b) it was sampled in the ${D.active_days} days before ${longDate(D.as_of)} but not in the last ${D.overdue_days} days (overdue).`;
  const flagged = D.flagged.map(({site, target}) => {
    const r = FC[site][target];
    return `<tr data-site="${esc(site)}" class="${r.level}">${siteCell(site)}<td>${esc(label(target))}</td><td class="n lim-${r.level}">${fmt(r.value, target)}${esc(unit(target))}</td>` +
      `<td class="n">${range(r, target)}</td><td>${esc(why(r))}</td></tr>`;
  });
  $('prio-flagged').innerHTML = '<div class="scroll short"><table id="p-flagged"></table></div>';
  table('p-flagged', '<th>Site</th><th>Measurement</th><th class="n">Forecast</th><th class="n">Likely range</th><th>Why</th>', flagged,
    D.forecasts.some(r => r.ok) ? 'No forecast is red or yellow this week.' : 'No forecasts could be made for this visit date, so no site is flagged by forecast.');
  const overdue = D.overdue.map(({site, days}) =>
    `<tr data-site="${esc(site)}">${siteCell(site)}<td>${longDate(SITES[site].last)}</td><td class="n">${days}</td></tr>`);
  $('prio-overdue').innerHTML = '<div class="scroll short"><table id="p-overdue"></table></div>';
  table('p-overdue', '<th>Site</th><th>Last sample</th><th class="n">Days since</th>', overdue, 'No site is overdue.');
}

function cell(r, t){
  if (!r?.ok) return `<td class="n na" title="${esc(r?.reason)}">–</td>`;
  const title = `Forecast ${fmt(r.value, t)}${unit(t)}${r.text ? `: ${why(r)}` : ''}. ` + (r.low != null ? `Likely range ${range(r, t)}. ` : '') +
    `Baseline (${T[t].baseline}) ${fmt(r.baseline, t)}. Last measured ${fmt(r.last, t)}, ${r.age} days before the visit.`;
  return `<td class="n${r.level ? ` lim-${r.level}` : ''}" title="${esc(title)}">${fmt(r.value, t)}<small>${range(r, t)}</small></td>`;
}

function renderWeek(){
  const q = $('w-search').value.trim().toLowerCase(), show = $('w-show').value;
  let sites = D.sites.filter(s => !q || s.id.includes(q) || s.name.toLowerCase().includes(q));
  if (show === 'forecast') sites = sites.filter(s => KEY.some(t => FC[s.id]?.[t]?.ok));
  if (show === 'flagged') sites = sites.filter(s => levelOf(s.id));
  sites.sort((a, b) => (a.name || '~').localeCompare(b.name || '~') || a.id.localeCompare(b.id));
  const cells = sites.flatMap(s => KEY.map(t => FC[s.id]?.[t]).filter(Boolean)), ok = cells.filter(r => r.ok);
  const red = ok.filter(r => r.level === 'red').length, yellow = ok.filter(r => r.level === 'yellow').length;
  $('w-summary').textContent = D.forecasts.some(r => r.ok)
    ? `${plural(ok.length, 'forecast')} across ${plural(sites.length, 'site')}: ${red} red, ${yellow} yellow.`
    : `No forecasts could be made for visits on ${longDate(D.visit)}. Hover over a dash to see why.`;
  const head = '<th>Site</th>' + KEY.map(t => `<th class="n">${esc(label(t))}<small>${esc(unit(t).trim()) || '&nbsp;'}</small></th>`).join('');
  table('w-table', head, sites.map(s => `<tr data-site="${esc(s.id)}" class="${levelOf(s.id)}">${siteCell(s.id)}${KEY.map(t => cell(FC[s.id]?.[t], t)).join('')}</tr>`), 'No sites match.');
}

// Recent readings over a limit
function renderLimitTables(){
  const rows = Object.entries(D.limits).map(([t, l]) => `<tr><td>${esc(l.label)}</td><td>${esc(l.text)}</td><td class="wrap"><small>${esc(l.basis)}</small></td></tr>`);
  for (const el of ['l-limits', 'a-limits']) {
    $(el).innerHTML = `<div class="scroll short"><table id="${el}-t"></table></div>`;
    table(`${el}-t`, '<th>Measurement</th><th>Acceptable</th><th>Basis</th>', rows, '');
  }
  for (const el of ['l-source', 'a-source']) $(el).textContent = `These limits are reference values pending confirmation. ${D.limits_source}`;
}

function renderOverLimit(){
  const start = shift(D.as_of, -D.recent_days);
  $('l-intro').textContent = `Readings taken from ${longDate(start)} to ${longDate(D.as_of)} (the ${D.recent_days} days before this report) that were outside one of the limits below, newest first.`;
  const rows = D.over_limit.map(r => `<tr data-site="${esc(r.site)}" class="red"><td>${esc(r.site)}</td><td>${esc(name(r.site))}</td><td>${longDate(r.date)}</td>` +
    `<td>${esc(label(r.target))}</td><td class="n lim-red">${fmt(r.value, r.target)}${esc(unit(r.target))}</td><td>${esc(D.limits[r.target].text)}</td></tr>`);
  const empty = D.newest && D.newest < start ? `No readings were taken in this period; the newest is from ${longDate(D.newest)}.` : 'No reading in this period was outside a limit.';
  table('l-table', '<th>Site code</th><th>Waterbody</th><th>Date</th><th>Measurement</th><th class="n">Value</th><th>Acceptable</th>', rows, empty);
}

// Sites
const siteSort = {key:'name', dir:1};
function renderSites(){
  const q = $('s-search').value.trim().toLowerCase(), {key, dir} = siteSort;
  const cmp = (a, b) => key === 'samples' ? a.samples - b.samples : String(a[key] || '~').localeCompare(String(b[key] || '~'));
  const sites = D.sites.filter(s => !q || s.id.includes(q) || s.name.toLowerCase().includes(q)).sort((a, b) => dir*cmp(a, b) || a.id.localeCompare(b.id));
  const th = (k, text, cls = '') => `<th data-sort="${k}" class="${cls}">${text}${k === key ? (dir > 0 ? ' ▲' : ' ▼') : ''}</th>`;
  table('s-table', th('name', 'Waterbody') + th('id', 'Site code') + th('samples', 'Sample dates', 'n') + th('first', 'First sample') + th('last', 'Last sample'),
    sites.map(s => `<tr data-site="${esc(s.id)}"><td>${esc(name(s.id))}</td><td>${esc(s.id)}</td><td class="n">${s.samples}</td><td>${s.first}</td><td>${s.last}</td></tr>`), 'No sites match.');
}
$('s-table').addEventListener('click', e => {
  const k = e.target.closest('th[data-sort]')?.dataset.sort; if (!k) return;
  siteSort.dir = siteSort.key === k ? -siteSort.dir : 1; siteSort.key = k; renderSites();
});

function timeTicks(axis){
  // Monthly, quarterly or yearly ticks on the 1st; Date.UTC rolls month overflow into later years.
  const years = (axis.max - axis.min) / 3.156e10, step = years > 2 ? 12 : years > 1 ? 3 : 1, y0 = new Date(axis.min).getUTCFullYear(), ticks = [];
  for (let m = 0; Date.UTC(y0, m, 1) <= axis.max; m += step) if (Date.UTC(y0, m, 1) >= axis.min) ticks.push({value:Date.UTC(y0, m, 1)});
  axis.ticks = ticks;
}

function renderSite(id){
  const s = SITES[id];
  charts.splice(0).forEach(c => c.destroy());
  if (!s) { $('site-title').textContent = `No site with code ${id}`; $('site-line').textContent = ''; $('site-forecast').innerHTML = $('site-charts').innerHTML = $('site-latest').innerHTML = ''; return; }
  $('site-title').textContent = `${name(id)} (${id})`;
  $('site-line').textContent = `${plural(s.samples, 'sample date')} from ${longDate(s.first)} to ${longDate(s.last)}.`;
  const fc = KEY.map(t => FC[id]?.[t]).filter(Boolean);
  $('site-forecast').innerHTML = `<h2>Forecast for ${longDate(D.visit)}</h2><div class="scroll short"><table id="site-fc"></table></div>`;
  table('site-fc', '<th>Measurement</th><th class="n">Forecast</th><th class="n">Likely range</th><th></th>', fc.map(r =>
    `<tr class="${r.level || ''}"><td>${esc(label(r.target))}</td><td class="n${r.level ? ` lim-${r.level}` : ''}">${r.ok ? fmt(r.value, r.target) + esc(unit(r.target)) : '–'}</td>` +
    `<td class="n">${r.ok ? range(r, r.target) : ''}</td><td class="na wrap">${esc(r.ok ? why(r) : r.reason)}</td></tr>`), 'No forecast for this site.');

  const series = D.series[id] || {};
  const shown = KEY.filter(t => series[t]?.length);
  $('site-charts').innerHTML = (typeof Chart === 'undefined' ? '<p class="error note">The charting library could not be loaded (it needs an internet connection), so charts are not shown.</p>' : '') +
    '<div class="charts">' + shown.map(t => `<div><h3>${esc(label(t))}${T[t].unit ? ` <small class="note">${esc(T[t].unit)}${T[t].log ? '; log scale, zeros shown at 1' : ''}</small>` : ''}</h3><div class="chart"><canvas id="chart-${t}"></canvas></div>` +
      (TR[id]?.[t] ? `<p class="note">Long-term trend: ${esc(lower(trendLine(TR[id][t])))}</p>` : '') + '</div>').join('') + '</div>';
  if (typeof Chart !== 'undefined') {
    const css = getComputedStyle(document.documentElement), c = n => css.getPropertyValue(n).trim();
    const xs = shown.flatMap(t => series[t].map(p => Date.parse(p[0]))), x0 = Math.min(...xs) - 15*864e5, x1 = Math.max(...xs) + 15*864e5;
    for (const t of shown) {
      // E. coli counts are skewed; zeros sit on the floor of the log axis.
      const y = v => T[t].log ? Math.max(v, 1) : v, lim = D.limits[t] || {};
      const lines = ['min', 'max'].filter(k => lim[k] != null).map(k => ({type:'line', label:k === 'max' ? `Limit (at most ${lim.max})` : `Limit (at least ${lim.min})`,
        data:[{x:x0, y:lim[k]}, {x:x1, y:lim[k]}], borderColor:c('--red'), borderDash:[5, 4], borderWidth:1.5, pointRadius:0, pointStyle:'line'}));
      const points = ok => series[t].filter(p => past(t, p[1]) !== ok).map(p => ({x:Date.parse(p[0]), y:y(p[1]), v:p[1]}));
      const dots = [['Reading', points(true), c('--ink')], ['Past a limit', points(false), c('--red')]].filter(d => d[1].length)
        .map(([label, data, color]) => ({type:'scatter', label, data, backgroundColor:color, pointBorderWidth:0, pointRadius:3}));
      charts.push(new Chart($(`chart-${t}`), {
        data:{datasets:[...dots, ...lines]},
        options:{responsive:true, maintainAspectRatio:false, animation:false,
          scales:{x:{type:'linear', min:x0, max:x1, afterBuildTicks:timeTicks, grid:{display:false}, border:{color:c('--ink')},
                     ticks:{color:c('--soft'), autoSkip:false, callback:v => new Date(v).toLocaleDateString('en-US', {month:'short', year:'numeric', timeZone:'UTC'})}},
                  y:{type:T[t].log ? 'logarithmic' : 'linear', grace:T[t].log ? 0 : '8%', grid:{color:c('--faint')}, border:{display:false}, ticks:{color:c('--soft')}}},
          plugins:{legend:{position:'top', align:'start', labels:{color:c('--ink'), usePointStyle:true, pointStyleWidth:16, boxHeight:6}},
                   tooltip:{callbacks:{title:items => new Date(items[0].parsed.x).toISOString().slice(0, 10),
                                       label:i => `${i.dataset.label.replace(/ \(.*/, '')}: ${fmt(i.raw.v ?? i.raw.y, t)}${unit(t)}`}}}}
      }));
    }
  }

  const byDate = {};
  for (const t of shown) for (const [d, v] of series[t]) (byDate[d] ??= {})[t] = v;
  const dates = Object.keys(byDate).sort().reverse().slice(0, D.latest_readings);
  table('site-latest', '<th>Date</th>' + KEY.map(t => `<th class="n">${esc(label(t))}<small>${esc(unit(t).trim()) || '&nbsp;'}</small></th>`).join(''),
    dates.map(d => `<tr><td>${d}</td>${KEY.map(t => `<td class="n${past(t, byDate[d][t]) ? ' lim-red' : ''}">${fmt(byDate[d][t], t)}</td>`).join('')}</tr>`),
    'No readings of these measurements at this site.');
}

// Data checks
function renderChecks(){
  table('c-rows', '<th>Survey</th><th class="n">Export row</th><th>Record ID</th><th>Problem</th>', D.excluded.map(r =>
    `<tr><td>${SOURCE[r.source]}</td><td class="n">${r.line}</td><td class="id">${esc(r.globalid) || '<span class="na">unreadable</span>'}</td><td class="wrap">${esc(r.reason)}</td></tr>`), 'None.');
  table('c-cells', '<th>Survey</th><th class="n">Export row</th><th>Record ID</th><th>Measurement</th><th class="n">Value entered</th><th>Problem</th>', D.invalid.map(r =>
    `<tr><td>${SOURCE[r.source]}</td><td class="n">${r.line}</td><td class="id">${esc(r.globalid) || '<span class="na">unreadable</span>'}</td><td>${esc(r.target)}</td>` +
    `<td class="n">${r.value == null ? '<span class="na">text, not shown</span>' : esc(r.value)}</td><td class="wrap">${esc(r.reason)}</td></tr>`), 'None.');
  table('c-names', '<th>Site code</th><th>Names entered</th>', D.name_conflicts.map(r =>
    `<tr data-site="${esc(r.site)}"><td>${esc(r.site)}</td><td>${r.names.map(([n, c]) => `${esc(n)} <span class="na">(${c})</span>`).join('<br>')}</td></tr>`), 'None.');
}

// About
function renderAbout(){
  $('a-what').textContent = `Each week this report estimates what a volunteer would measure at each site on a visit ${D.lead_days} days later. ` +
    `The estimates come from computer models that learned from the council’s past readings: each uses the site’s own recent readings, the time of year, and the other measurements taken there. ` +
    `A forecast uses only readings taken at least ${D.lead_days + D.delay_days} days before the visit, allowing ${D.delay_days} days for results to come back.`;
  $('a-test').textContent = 'The forecasts were tested on readings from January 2025 to April 2026, which the models never saw while they were built. “Typical miss” is the average gap between the forecast and the actual reading.';
  const compared = t => t.status === 'positive_signal' ? `Errors ${Math.round(t.improvement)}% smaller than ${t.baseline}`
    : t.status === 'baseline_selected' ? `Uses ${t.baseline}; the model did not do better` : `No clear gain over ${t.baseline}`;
  table('a-table', '<th>Measurement</th><th>Compared with the baseline</th><th class="n">Typical miss</th><th class="n">Baseline’s typical miss</th><th class="n">Readings inside likely range</th><th class="n">Readings tested</th>',
    D.targets.map(t => `<tr><td><b>${esc(t.label)}</b></td><td class="wrap">${esc(compared(t))}${t.log ? '*' : ''}</td><td class="n">${fmt(t.miss, t.id)}${esc(unit(t.id))}</td>` +
      `<td class="n">${fmt(t.baseline_miss, t.id)}${esc(unit(t.id))}</td><td class="n">${t.coverage == null ? '–' : Math.round(100*t.coverage) + '%'}</td><td class="n">${t.tested.toLocaleString()}</td></tr>`), '');
  $('a-notes').textContent = `* E. coli errors are compared by ratio rather than difference (on a log scale), so being off by half counts the same at 50 as at 5,000; a few very high counts would otherwise dominate. ` +
    `The likely range is built to hold ${Math.round(10*D.range_level)} in 10 readings; the column shows how often it did.`;
}

// Trends
const slopeNum = v => { const a = Math.abs(v); return a >= 10 ? a.toFixed(0) : a >= 1 ? a.toFixed(1) : a.toPrecision(2).replace(/\.?0+$/, ''); };
const slopeText = (v, m) => `${slopeNum(v)}${TS[m].unit === '%' ? '%' : TS[m].unit ? ` ${TS[m].unit}` : ''}`;
const signed = (v, m) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${slopeText(v, m)}`;
const lower = s => s[0].toLowerCase() + s.slice(1);
function trendLine(r){
  const years = `${r.first}–${r.last}`;
  if (r.trend === 'no clear trend') return `No clear trend, ${years}`;
  const dir = r.trend === 'up' ? 'Up' : 'Down';
  return r.slope ? `${dir} about ${slopeText(r.slope, r.measurement)} per year, ${years}` : `${dir}, by too little per year to put a number on, ${years}`;
}

function renderTrends(){
  const R = D.trend_rules, first = Math.min(...D.trends.map(r => r.first)), last = Math.max(...D.trends.map(r => r.last));
  $('t-intro').textContent = `Have readings changed over the years? This page looks at the sites with long records, ${first} to ${last}, one site and measurement at a time.`;
  $('t-summary').innerHTML = Object.entries(TS).map(([m, s]) => {
    const flat = s.sites - s.slope_up - s.slope_down;
    const clear = s.clear_up + s.clear_down ? `Clear trends at ${plural(s.clear_up + s.clear_down, 'site')}: ${s.clear_up} up, ${s.clear_down} down.` : 'No site shows a clear trend.';
    let drift = `Counting every tested site, readings drifted up at ${s.slope_up} and down at ${s.slope_down}${flat ? `, with no change at ${flat}` : ''}; ` +
      (s.median_slope ? `the typical change was ${signed(s.median_slope, m)} per year.` : 'the typical site showed no change.');
    if (s.sign_p != null && s.sign_p < .05) drift += ` That many more sites going ${s.slope_up > s.slope_down ? 'up than down' : 'down than up'} is unlikely to be chance, although nearby sites share the same weather.`;
    return `<p><b>${esc(s.label)}</b>: ${plural(s.sites, 'site')} tested. ${clear} ${drift}</p>`;
  }).join('');
  table('t-table', '<th>Site</th><th>Measurement</th><th>Years</th><th class="n">Change per year</th><th>Direction</th>',
    D.trends.filter(r => r.trend !== 'no clear trend').map(r => `<tr data-site="${esc(r.site)}">${siteCell(r.site)}<td>${esc(TS[r.measurement].label)}</td><td>${r.first}–${r.last}</td>` +
      `<td class="n">${r.slope ? signed(r.slope, r.measurement) : 'too small to measure'}</td><td>${r.trend}</td></tr>`), 'No site shows a clear trend.');
  $('t-yearly-note').textContent = 'Share of readings past the reference limit each year, at the sites tested for trends. Only complete years are shown. ' +
    'These shares also depend on how many visits fell in summer each year and on which sites were sampled, so read them as context, not as trends.';
  const phrase = m => { const l = D.limits[m]; return `${l.max != null ? `over ${l.max}` : `under ${l.min}`}${unit(m)}`; };
  $('t-charts').innerHTML = (typeof Chart === 'undefined' ? '<p class="error note">The charting library could not be loaded (it needs an internet connection), so charts are not shown.</p>' : '') +
    Object.keys(D.trend_yearly).map(m => `<div><h3>${esc(label(m))} ${esc(phrase(m))}</h3><div class="chart"><canvas id="tchart-${m}"></canvas></div></div>`).join('');
  const skewed = Object.values(TS).filter(s => s.unit === '%').map(s => s.label.replace(/ \(.*/, '').replace(/^(?!E\. )./, c => c.toLowerCase()));
  $('t-how').innerHTML = [
    `A trend is called clear only when it is unlikely to be chance even after allowing for all ${R.tests} site-and-measurement combinations tested together (an adjusted q-value below ${R.clear_q}). “No clear trend” does not mean nothing changed: the record may be too short or too noisy to tell.`,
    `A site is tested only if it has readings in at least ${R.min_years} different years spanning at least ${R.min_span} years, and at least ${R.min_seasons} seasons that were each sampled in ${R.min_season_years} or more years. Readings are reduced to one value per season and year, so a heavily sampled year does not count more, and each season is compared only with the same season in other years.`,
    `Changes in ${skewed.slice(0, -1).join(', ')} and ${skewed.at(-1)} are given in percent per year, because these readings vary over a very wide range.`,
    `E. coli sample volumes grew from 1 mL to 2–3 mL over the years, which turns many former zero counts into small numbers. To avoid a false rise, E. coli readings below ${Math.round(R.ecoli_detection)} per 100 mL (one colony on a 1 mL plate) are all treated as below detection.`,
    'A trend says that readings changed, not why. Development, restoration, beaver activity or a moved sampling spot can each cause one.',
    'Sample times are mostly not recorded. A shift toward afternoon visits would raise temperature and lower oxygen readings without any real change in the stream.',
    'Some site codes were entered under more than one waterbody name (see Data checks), so a few site histories may combine different places.'
  ].map(s => `<li>${esc(s)}</li>`).join('');
}

function renderTrendCharts(){
  // Drawn on first view: a chart created inside a hidden section has no size.
  if (trendCharts || typeof Chart === 'undefined') return;
  const css = getComputedStyle(document.documentElement), c = n => css.getPropertyValue(n).trim();
  trendCharts = Object.entries(D.trend_yearly).map(([m, rows]) => new Chart($(`tchart-${m}`), {
    type:'line', data:{labels:rows.map(r => r.year), datasets:[{label:'Share past the limit', data:rows.map(r => r.share == null ? null : 100*r.share),
      borderColor:c('--ink'), backgroundColor:c('--ink'), pointRadius:3, borderWidth:1.5}]},
    options:{responsive:true, maintainAspectRatio:false, animation:false,
      scales:{x:{grid:{display:false}, border:{color:c('--ink')}, ticks:{color:c('--soft')}},
              y:{min:0, grace:'10%', grid:{color:c('--faint')}, border:{display:false}, ticks:{color:c('--soft'), callback:v => `${v}%`}}},
      plugins:{legend:{display:false}, tooltip:{callbacks:{label:i => { const r = rows[i.dataIndex]; return `${Math.round(100*r.share)}% of ${plural(r.readings, 'reading')} at ${plural(r.sites, 'site')}`; }}}}}
  }));
}

// Map: only when the build found sampling-site locations. Leaflet loads on first view, so other pages never fetch it.
const LEAFLET = 'https://unpkg.com/leaflet@1.9.4/dist/';
const STATUS = {red:'Red forecast this week', yellow:'Yellow forecast this week', normal:'Forecast within the limits', none:'No forecast this week'};
const siteStatus = id => levelOf(id) || (KEY.some(t => FC[id]?.[t]?.ok) ? 'normal' : 'none');
let map = null;
const load = (tag, attrs) => new Promise((ok, fail) => {
  const e = Object.assign(document.createElement(tag), attrs, {crossOrigin:''});
  e.onload = ok; e.onerror = () => fail(new Error(`Could not load ${attrs.src || attrs.href}`));
  document.head.append(e);
});

function renderMapText(){
  const n = Object.keys(D.locations).length, count = s => Object.keys(D.locations).filter(id => siteStatus(id) === s).length;
  $('m-intro').textContent = `${n} of ${plural(D.sites.length, 'site')} have a sampling location. Colours show the forecast for visits on ${longDate(D.visit)}. Click a site for its latest readings.`;
  $('m-key').innerHTML = ['red', 'yellow', 'normal', 'none'].map(s => `<span class="nowrap"><span class="dot ${s}"></span>${STATUS[s]} (${count(s)})</span>`).join(' &nbsp; ');
}

function popup(id, status){
  const series = D.series[id] || {};
  const rows = KEY.filter(t => series[t]?.length).map(t => { const [d, v] = series[t].at(-1);
    return `<tr><td>${esc(label(t))}</td><td class="n${past(t, v) ? ' lim-red' : ''}">${fmt(v, t)}${esc(unit(t))}</td><td>${d}</td></tr>`; }).join('');
  return `<b>${esc(name(id))}</b> <span class="na">${esc(id)}</span><br>${STATUS[status]}` +
    (rows ? `<table><thead><tr><th>Latest reading</th><th></th><th></th></tr></thead><tbody>${rows}</tbody></table>` : '<br>') +
    `<a href="#site/${encodeURIComponent(id)}">Site history</a>`;
}

async function renderMap(){
  if (map) { if (map !== 'loading') map.invalidateSize(); return; }
  map = 'loading';
  try {
    await Promise.all([load('link', {rel:'stylesheet', href:`${LEAFLET}leaflet.css`, integrity:'sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY='}),
                       load('script', {src:`${LEAFLET}leaflet.js`, integrity:'sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo='})]);
  } catch (e) {
    $('m-map').innerHTML = '<p class="error note">The map library could not be loaded (it needs an internet connection), so the map is not shown.</p>';
    map = null; return;
  }
  const css = getComputedStyle(document.documentElement), c = n => css.getPropertyValue(n).trim();
  const color = {red:c('--red'), yellow:c('--yellow'), normal:c('--blue'), none:c('--soft')}, rank = {none:0, normal:1, yellow:2, red:3};
  map = L.map('m-map', {scrollWheelZoom:false});
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom:19,
    attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'}).addTo(map);
  // Flagged sites are drawn last so they sit on top of nearby sites.
  const points = Object.entries(D.locations).map(([id, ll]) => [id, ll, siteStatus(id)]).sort((a, b) => rank[a[2]] - rank[b[2]]);
  for (const [id, ll, s] of points)
    L.circleMarker(ll, {radius:s === 'none' ? 5 : 7, color:color[s], weight:2, fillColor:color[s], fillOpacity:s === 'none' ? .15 : .85})
      .bindPopup(popup(id, s), {maxWidth:360, autoPanPaddingTopLeft:[50, 16]}).addTo(map);
  map.fitBounds(L.latLngBounds(points.map(p => p[1])).pad(.1), {maxZoom:14});
}

// Navigation
function show(){
  const hash = decodeURIComponent(location.hash.slice(1)), [view, id] = hash.startsWith('site/') ? ['site', hash.slice(5)] :
    [['limits', 'sites', 'trends', 'checks', 'about', ...(D.locations ? ['map'] : [])].includes(hash) ? hash : 'week'];
  const tab = view === 'site' ? 'sites' : view;
  document.querySelectorAll('nav a').forEach(a => a.classList.toggle('on', a.dataset.view === tab));
  document.querySelectorAll('.view').forEach(v => v.classList.toggle('on', v.id === `view-${view}`));
  if (view === 'site') renderSite(id);
  if (view === 'trends') renderTrendCharts();
  if (view === 'map') renderMap();
  window.scrollTo(0, 0);
}
window.addEventListener('hashchange', show);
document.querySelector('main').addEventListener('click', e => {
  const tr = e.target.closest('tr[data-site]'); if (tr) location.hash = `site/${tr.dataset.site}`;
});
['w-search', 'w-show'].forEach(id => $(id).addEventListener('input', renderWeek));
$('s-search').addEventListener('input', renderSites);

$('dataline').textContent = `Forecasts issued ${longDate(D.as_of)} for visits on ${longDate(D.visit)}. Built from the data export of ${longDate(D.snapshot)}, covering ${plural(D.sites.length, 'site')}.`;
const built = D.built_at.split(' ');
$('footer').innerHTML = `<p>Last updated ${longDate(built[0])} at ${built[1]} UTC. Newest sample: ${longDate(D.newest)}.</p>` +
  '<p>Research prototype for the Sno-King Watershed Council. Not approved for health advisories. Models trained on readings through 2024.</p>';
$('week-explain').textContent = `Each value is the forecast for a visit on ${longDate(D.visit)}. It uses only readings from ${longDate(shift(D.visit, -D.lead_days - D.delay_days))} or earlier, ` +
  `because lab results can take ${D.delay_days} days. The small figures under each value are its likely range: the span that should contain about ${Math.round(10*D.range_level)} in 10 actual readings.`;
document.querySelectorAll('.yellow-chance').forEach(e => e.textContent = `${Math.round(100*D.yellow_chance)}%`);
document.querySelectorAll('.range-share').forEach(e => e.textContent = `${Math.round(10*D.range_level)} in 10`);
document.querySelectorAll('.max-age').forEach(e => e.textContent = D.max_age_days);
if (!D.forecasts.some(r => r.ok)) $('w-show').value = '';
if (D.locations) { document.querySelector('nav a[data-view="map"]').hidden = false; renderMapText(); }
renderFreshness(); renderPriorities(); renderWeek(); renderLimitTables(); renderOverLimit(); renderSites(); renderTrends(); renderChecks(); renderAbout(); show();
