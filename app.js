// Neighbourly — map app
// Data: tiles/{ew,ca,us}/{z}/{x}/{y}.pbf (layer "n"), built by data/build_uk.py, build_ca.py, build_us.py
// Shared properties: k country ("ca"/"us"; England & Wales has none), c code, n name, la area, s safety, h housing, p, lam.
// Canada adds csi, chg, svc (police service), m (exact/regional/metro/estimate/none).
// USA adds city, cpop, vio, pro, rate, pv, cty.
// England & Wales properties:
//   c code, n name, la council area, pop residents,
//   cr crimes in 12 months (null = no police data), pv crimes the year before,
//   rate crimes per 1,000 residents, s safety 0-100 (-1 = no data),
//   p median sale price, ps number of sales, lam council-area median price,
//   h housing score 0-100 for "cheaper is better" (-1 = too few sales),
//   t top crime types "Type:count|Type:count", busy 1 = city centre (few residents, many visitors)
{
const TOKEN = (window.NEIGHBOURLY_CONFIG || {}).mapboxToken;
mapboxgl.accessToken = TOKEN;

const $ = id => document.getElementById(id);
const COL = { g: '#2ecc71', y: '#f4c430', r: '#e8453c', n: '#8a8f98' };
const WORD = { g: 'Great place to live', y: 'Okay — worth a closer look', r: 'Think twice', n: 'Not enough data yet' };
const esc = s => String(s ?? '').replace(/[&<>"']/g, m => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
const money = (v, sym = '£') => sym + (v >= 1e6 ? (v / 1e6).toFixed(2) + 'm' : Math.round(v / 1000) + 'k');
const gbp = v => money(v);

// ---------- Scoring (same maths in the map paint and the panel) ----------
let saved = {};
try { saved = JSON.parse(localStorage.getItem('nb-prefs') || '{}'); } catch (e) {}
const st = { w: saved.w ?? 60, mode: saved.mode || 'afford', sel: null, sat: !!saved.sat };
const save = () => { try { localStorage.setItem('nb-prefs', JSON.stringify({ w: st.w, mode: st.mode, sat: st.sat })); } catch (e) {} };

function score(p) {
  if (p.s < 0) return null;
  if (p.h < 0) return Math.round(p.s) / 10;            // safety only
  const h = st.mode === 'afford' ? p.h : 100 - p.h;
  return Math.round((st.w * p.s + (100 - st.w) * h) / 100) / 10;
}
const band = s => s == null ? 'n' : s >= 7 ? 'g' : s >= 4 ? 'y' : 'r';

function scoreExpr() {
  const h = st.mode === 'afford' ? ['get', 'h'] : ['-', 100, ['get', 'h']];
  return ['case',
    ['<', ['get', 's'], 0], -1,
    ['<', ['get', 'h'], 0], ['get', 's'],
    ['/', ['+', ['*', st.w, ['get', 's']], ['*', 100 - st.w, h]], 100]];
}
function colorExpr() {
  const s = scoreExpr();
  return ['case', ['<', s, 0], COL.n, ['>=', s, 69.5], COL.g, ['>=', s, 39.5], COL.y, COL.r];
}

// ---------- Map ----------
const STYLE = { map: 'mapbox://styles/mapbox/standard', sat: 'mapbox://styles/mapbox/standard-satellite' };
const map = new mapboxgl.Map({
  container: 'map',
  style: st.sat ? STYLE.sat : STYLE.map,
  projection: 'globe',
  center: [-2.5, 30], zoom: 1.4,
  config: { basemap: { lightPreset: 'night', showPointOfInterestLabels: false } },
  attributionControl: true
});
map.addControl(new mapboxgl.NavigationControl({ showCompass: true }), 'bottom-right');

const SOURCES = [{ id: 'ew', min: 4, max: 11 }, { id: 'ca', min: 2, max: 8 }, { id: 'us', min: 3, max: 9 }];
const FILLS = SOURCES.map(s => s.id + '-fill');
const base = location.href.replace(/[#?].*$/, '').replace(/[^/]*$/, '');
function addLayers() {
  map.setFog({ color: 'rgb(20,30,60)', 'high-color': 'rgb(36,92,223)', 'horizon-blend': 0.03, 'space-color': 'rgb(2,4,12)', 'star-intensity': 0.7 });
  for (const src of SOURCES) {
    const id = src.id;
    if (map.getSource(id)) continue;
    map.addSource(id, { type: 'vector', tiles: [base + `tiles/${id}/{z}/{x}/{y}.pbf`], minzoom: src.min, maxzoom: src.max, promoteId: 'c' });
    map.addLayer({ id: id + '-fill', type: 'fill', source: id, 'source-layer': 'n', slot: 'middle',
      paint: { 'fill-color': colorExpr(), 'fill-opacity': ['case', ['boolean', ['feature-state', 'hover'], false], 0.6, 0.38], 'fill-emissive-strength': 1 } });
    map.addLayer({ id: id + '-line', type: 'line', source: id, 'source-layer': 'n', slot: 'middle',
      paint: { 'line-color': colorExpr(), 'line-width': ['interpolate', ['linear'], ['zoom'], 4, 0.3, 10, 1.2, 14, 2.2], 'line-opacity': 0.9, 'line-emissive-strength': 1 } });
    map.addLayer({ id: id + '-sel', type: 'line', source: id, 'source-layer': 'n', slot: 'top',
      filter: ['==', ['get', 'c'], st.sel?.c || ''],
      paint: { 'line-color': '#ffffff', 'line-width': ['interpolate', ['linear'], ['zoom'], 4, 1.5, 14, 4], 'line-emissive-strength': 1 } });
  }
}
map.on('style.load', addLayers);

function repaint() {
  for (const { id } of SOURCES) {
    if (!map.getLayer(id + '-fill')) continue;
    map.setPaintProperty(id + '-fill', 'fill-color', colorExpr());
    map.setPaintProperty(id + '-line', 'line-color', colorExpr());
    map.setFilter(id + '-sel', ['==', ['get', 'c'], st.sel?.c || '']);
  }
}

// Hover + click
let hover = null;   // { source, id }
const pop = new mapboxgl.Popup({ closeButton: false, closeOnClick: false, offset: 12, className: 'nb-pop' });
const unhover = () => { if (hover) map.setFeatureState({ source: hover.source, sourceLayer: 'n', id: hover.id }, { hover: false }); hover = null; };
for (const layer of FILLS) {
  map.on('mousemove', layer, e => {
    const f = e.features[0]; if (!f) return;
    map.getCanvas().style.cursor = 'pointer';
    if (!hover || hover.id !== f.id || hover.source !== f.source) {
      unhover(); hover = { source: f.source, id: f.id };
      map.setFeatureState({ source: f.source, sourceLayer: 'n', id: f.id }, { hover: true });
    }
    const s = score(f.properties);
    pop.setLngLat(e.lngLat).setHTML(`<b>${esc(f.properties.n)}</b><br>${s == null ? 'No data' : s.toFixed(1) + ' / 10'}`).addTo(map);
  });
  map.on('mouseleave', layer, () => { map.getCanvas().style.cursor = ''; unhover(); pop.remove(); });
  map.on('click', layer, e => { const f = e.features[0]; if (f) select(f.properties); });
}

// Gentle spin until someone touches the globe
let spinning = !matchMedia('(prefers-reduced-motion: reduce)').matches;
function spin() {
  if (!spinning || map.getZoom() > 3) return;
  const c = map.getCenter(); c.lng -= 6;
  map.easeTo({ center: c, duration: 1000, easing: n => n });
}
['mousedown', 'touchstart', 'wheel', 'dragstart'].forEach(ev => map.on(ev, () => { spinning = false; }));
map.on('moveend', spin);
map.on('load', spin);

// ---------- Panel ----------
const panel = $('panel');
const bar = (v, c) => `<div class="bar"><div style="width:${Math.max(3, v)}%;background:${c}"></div></div>`;
// ---------- Panel text, per country ----------
const pct = (a, b) => Math.round((a / b - 1) * 100);
const vs = (a, b) => { const d = pct(a, b); return `${Math.abs(d)}% ${d < 0 ? 'below' : 'above'}`; };
const safeRow = (p, body) => `<div class="row"><div class="lab"><span>Safety</span><span>${Math.round(p.s)} / 100</span></div>${bar(p.s, COL[band(p.s / 10)])}${body}</div>`;
const houseRow = (p, body) => { const hs = st.mode === 'afford' ? p.h : 100 - p.h;
  return `<div class="row"><div class="lab"><span>Housing</span><span>${Math.round(hs)} / 100</span></div>${bar(hs, COL[band(hs / 10)])}${body}</div>`; };
const noHouse = why => `<div class="row"><div class="lab"><span>Housing</span><span>not scored</span></div><p class="fact">${why} So the score uses safety only.</p></div>`;
const trendTxt = (now, before) => before ? ` ${now <= before ? 'Down' : 'Up'} ${Math.abs(pct(now, before))}% on the year before.` : '';

function safetyEW(p) {
  if (p.s < 0) return `<p class="warn">No police data here. Greater Manchester Police have not published street-level crime figures to police.uk, so we can't score safety.</p>`;
  const types = String(p.t || '').split('|').filter(Boolean).map(x => x.split(':'));
  return safeRow(p, `<p class="fact">${Number(p.rate).toFixed(0)} reported crimes per 1,000 residents in the last 12 months (${Number(p.cr).toLocaleString()} in total).
      Safer than ${Math.round(p.s)}% of neighbourhoods in England and Wales.${trendTxt(p.cr, p.pv)}</p>
      ${types.length ? `<p class="fact">Most common: ${types.map(([k, v]) => `${esc(k)} (${Number(v).toLocaleString()})`).join(', ')}.</p>` : ''}`)
    + (p.busy ? `<p class="warn">Busy centre: few people live here but many visit, so crime per resident looks higher than it feels for someone living nearby.</p>` : '');
}
function housingEW(p) {
  if (p.h < 0) return noHouse(`Fewer than 5 home sales in the last 12 months${p.ps ? ` (${p.ps})` : ''}.`);
  return houseRow(p, `<p class="fact">Median sale price ${money(p.p)} from ${Number(p.ps).toLocaleString()} sales, ${vs(p.p, p.lam)} the ${esc(p.la)} median (${money(p.lam)}).</p>`);
}
const CA_SOURCE = {
  exact: svc => `Police: ${esc(svc)}.`,
  regional: svc => `Police: ${esc(svc)}, which covers this whole region.`,
  metro: svc => `This town's own police figures aren't published separately, so this is the average for the ${esc(svc)}.`,
  estimate: svc => `Estimate: figures from the nearest rural police detachment (${esc(svc)}).`
};
function safetyCA(p) {
  if (p.s < 0) return `<p class="warn">No published police figures cover this area, so we can't score safety.</p>`;
  return safeRow(p, `<p class="fact">Crime Severity Index ${Number(p.csi).toFixed(0)} in 2025 (Canada overall: 75; lower is safer). The index weights each crime by how serious it is.
      Safer than ${Math.round(p.s)}% of Canadian police areas.${p.chg != null ? ` ${p.chg <= 0 ? 'Down' : 'Up'} ${Math.abs(Math.round(p.chg))}% on 2024.` : ''}</p>
      <p class="fact">${CA_SOURCE[p.m](p.svc)}</p>`)
    + (p.m === 'estimate' ? `<p class="warn">This safety score is an estimate from a nearby police detachment, not this place's own figures.</p>` : '');
}
function housingCA(p) {
  if (p.h < 0) return noHouse('Home values are only published for places with 5,000 or more residents.');
  return houseRow(p, `<p class="fact">Median home value ${money(p.p, 'C$')} (owner estimates, 2021 Census), ${vs(p.p, p.lam)} the ${esc(p.la.split(', ').pop())} median (${money(p.lam, 'C$')}).</p>`);
}
function safetyUS(p) {
  if (p.s < 0) return `<p class="warn">No city or town police figures cover this ZIP. It's probably policed by the county sheriff, whose FBI figures don't come with the population needed to work out a rate.</p>`;
  const per = n => (n / p.cpop * 1000).toFixed(1);
  return safeRow(p, `<p class="fact">${Number(p.rate).toFixed(0)} reported crimes per 1,000 residents in 2025 for ${esc(p.city)} (${per(p.vio)} violent, ${per(p.pro)} property).
      Safer than ${Math.round(p.s)}% of US cities and towns.${trendTxt(p.vio + p.pro, p.pv)}</p>
      <p class="fact">The figure is for the whole of ${esc(p.city)}, not just this ZIP.</p>`);
}
function housingUS(p) {
  if (p.h < 0) return noHouse('Zillow has no home value for this ZIP.');
  return houseRow(p, `<p class="fact">Typical home value ${money(p.p, '$')} (Zillow, Nov 2026), ${vs(p.p, p.lam)} the ${esc(p.cty)} median ZIP (${money(p.lam, '$')}).</p>`);
}

function render() {
  repaint();
  $('wv').textContent = `Safety ${st.w}% · Housing ${100 - st.w}%`;
  $('w').value = st.w;
  $('pAfford').setAttribute('aria-pressed', st.mode === 'afford');
  $('pPrest').setAttribute('aria-pressed', st.mode !== 'afford');
  const p = st.sel; if (!p) return;
  const s = score(p), b = band(s);
  let html = `<p class="where">${esc(p.la)}</p><h2>${esc(p.n)}</h2>
    <div class="score"><div class="dial" style="background:${COL[b]}">${s == null ? '–' : s.toFixed(1)}</div>
    <div class="verdict">${WORD[b]}<small>${s == null ? '' : 'out of 10, from safety and housing'}</small></div></div>`;
  html += p.k === 'ca' ? safetyCA(p) : p.k === 'us' ? safetyUS(p) : safetyEW(p);
  html += p.k === 'ca' ? housingCA(p) : p.k === 'us' ? housingUS(p) : housingEW(p);
  $('pbody').innerHTML = html;
}
function select(p, fly) {
  st.sel = p; panel.classList.add('open'); spinning = false;
  if (fly) map.flyTo({ center: fly, zoom: Math.max(map.getZoom(), 12.5), padding: padding(), essential: true });
  render();
}
function padding() { return innerWidth > 900 ? { right: 420, left: 0, top: 0, bottom: 0 } : { bottom: innerHeight * 0.55, top: 0, left: 0, right: 0 }; }
$('close').onclick = () => { panel.classList.remove('open'); st.sel = null; render(); };
$('w').addEventListener('input', e => { st.w = +e.target.value; save(); render(); });
$('pAfford').onclick = () => { st.mode = 'afford'; save(); render(); };
$('pPrest').onclick = () => { st.mode = 'prestige'; save(); render(); };

// ---------- Modes, countries, style ----------
let toastT;
function toast(t) { const el = $('toast'); el.textContent = t; el.style.display = 'block'; clearTimeout(toastT); toastT = setTimeout(() => el.style.display = 'none', 4000); }
$('mVac').onclick = () => toast('Vacation mode is next on the list: top-rated places to visit, with ratings and reviews.');
$('countries').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  spinning = false;
  const go = { uk: [[-1.9, 52.6], 5.6], ca: [[-96, 57], 2.8], us: [[-98, 39], 3.4] }[b.dataset.c];
  if (go) map.flyTo({ center: go[0], zoom: go[1], essential: true });
  else toast(`${b.textContent.replace(' · soon', '')} is coming soon.`);
});
$('style').textContent = st.sat ? 'Map' : 'Satellite';
$('style').onclick = () => {
  st.sat = !st.sat; save();
  $('style').textContent = st.sat ? 'Map' : 'Satellite';
  map.setStyle(st.sat ? STYLE.sat : STYLE.map, { config: { basemap: { lightPreset: 'night', showPointOfInterestLabels: false } } });
};

// ---------- Search: our neighbourhood names first, then Mapbox addresses ----------
let NAMES = [];
for (const f of ['names', 'names_ca', 'names_us']) fetch(`data/${f}.json`).then(r => r.json()).then(d => { NAMES = NAMES.concat(d); }).catch(() => {});
const norm = s => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]/g, '');
let hits = [], hi = 0, seq = 0, timer, goNow = false;
const sug = $('sug');
function showSug() {
  sug.style.display = hits.length ? 'block' : 'none';
  sug.innerHTML = hits.map((h, i) => `<li role="option" class="${i === hi ? 'on' : ''}" data-i="${i}"><span>${esc(h.label)}</span><small>${esc(h.sub)}</small></li>`).join('');
}
function msg(t) { $('msg').textContent = t; }
async function lookup(q) {
  const n = norm(q), my = ++seq;
  // rank: exact name, then starts with, then a word starts with, then contains anywhere
  const rank = x => { const t = norm(x[1]); return t === n ? 0 : t.startsWith(n) ? 1 : x[1].toLowerCase().split(/[^a-z0-9]+/).some(w => w.startsWith(q.trim().toLowerCase())) ? 2 : 3; };
  const local = n.length < 2 ? [] : NAMES.filter(x => norm(x[1]).includes(n) || norm(x[2]) === n)
    .sort((a, b) => rank(a) - rank(b)).slice(0, 4)
    .map(x => ({ label: x[1], sub: x[2], center: [x[3], x[4]], code: x[0] }));
  hits = local; hi = 0; showSug();
  if (q.trim().length < 3 || !TOKEN) { if (goNow && hits.length) { goNow = false; pick(hits[0]); } return; }
  try {
    const u = `https://api.mapbox.com/search/geocode/v6/forward?q=${encodeURIComponent(q)}&country=gb,ca,us&autocomplete=true&limit=5&access_token=${TOKEN}`;
    const d = await (await fetch(u)).json();
    if (my !== seq) return;
    const geo = (d.features || []).map(f => ({ label: f.properties.name, sub: f.properties.place_formatted || '', center: f.geometry.coordinates }));
    hits = [...local, ...geo].slice(0, 8); hi = 0; showSug();
    if (goNow && hits.length) { goNow = false; return pick(hits[0]); }
    goNow = false;
    if (!hits.length) msg('No match. Try a full postcode or ZIP, or a street and town.');
  } catch (e) { goNow = false; if (!hits.length) msg('Search is offline right now. Try again in a moment.'); }
}
$('q').addEventListener('input', e => { msg(''); goNow = false; clearTimeout(timer); timer = setTimeout(() => { timer = null; lookup(e.target.value); }, 200); });
$('q').addEventListener('keydown', e => {
  if (!hits.length) return;
  if (e.key === 'ArrowDown') { hi = (hi + 1) % hits.length; showSug(); e.preventDefault(); }
  if (e.key === 'ArrowUp') { hi = (hi - 1 + hits.length) % hits.length; showSug(); e.preventDefault(); }
  if (e.key === 'Escape') { hits = []; showSug(); }
});
sug.addEventListener('pointerdown', e => { const li = e.target.closest('li'); if (li) { e.preventDefault(); pick(hits[+li.dataset.i]); } });
// Enter before suggestions have arrived: search now and go to the best match
$('f').addEventListener('submit', e => {
  e.preventDefault();
  const q = $('q').value;
  if (timer || !hits.length) { clearTimeout(timer); timer = null; if (q.trim().length < 2) return; goNow = true; lookup(q); }
  else if (hits[hi]) pick(hits[hi]);
});
document.addEventListener('pointerdown', e => { if (!e.target.closest('form')) { hits = []; showSug(); } });

let pin;
function pick(h) {
  seq++; clearTimeout(timer); timer = null; goNow = false; hits = []; showSug(); $('q').value = h.label; $('q').blur(); spinning = false;
  pin?.remove(); pin = new mapboxgl.Marker({ color: '#7cc4ff' }).setLngLat(h.center).addTo(map);
  map.flyTo({ center: h.center, zoom: 13, padding: padding(), essential: true });
  // once the map has arrived, find the neighbourhood under the point
  map.once('idle', () => {
    const f = map.queryRenderedFeatures(map.project(h.center), { layers: FILLS.filter(l => map.getLayer(l)) })[0];
    if (f) select(f.properties);
    else msg('That place is outside the areas we cover so far: England, Wales, Canada and the USA.');
  });
}
}
