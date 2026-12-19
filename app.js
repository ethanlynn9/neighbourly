// Neighbourly — map app
// Data: tiles/ew/{z}/{x}/{y}.pbf (layer "n"), built by data/build_uk.py
// Feature properties:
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
const gbp = v => '£' + (v >= 1e6 ? (v / 1e6).toFixed(2) + 'm' : Math.round(v / 1000) + 'k');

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

const base = location.href.replace(/[#?].*$/, '').replace(/[^/]*$/, '');
function addLayers() {
  map.setFog({ color: 'rgb(20,30,60)', 'high-color': 'rgb(36,92,223)', 'horizon-blend': 0.03, 'space-color': 'rgb(2,4,12)', 'star-intensity': 0.7 });
  if (map.getSource('ew')) return;
  map.addSource('ew', { type: 'vector', tiles: [base + 'tiles/ew/{z}/{x}/{y}.pbf'], minzoom: 4, maxzoom: 11, promoteId: 'c' });
  map.addLayer({ id: 'n-fill', type: 'fill', source: 'ew', 'source-layer': 'n', slot: 'middle',
    paint: { 'fill-color': colorExpr(), 'fill-opacity': ['case', ['boolean', ['feature-state', 'hover'], false], 0.6, 0.38], 'fill-emissive-strength': 1 } });
  map.addLayer({ id: 'n-line', type: 'line', source: 'ew', 'source-layer': 'n', slot: 'middle',
    paint: { 'line-color': colorExpr(), 'line-width': ['interpolate', ['linear'], ['zoom'], 6, 0.4, 10, 1.2, 14, 2.2], 'line-opacity': 0.9, 'line-emissive-strength': 1 } });
  map.addLayer({ id: 'n-sel', type: 'line', source: 'ew', 'source-layer': 'n', slot: 'top',
    filter: ['==', ['get', 'c'], st.sel?.c || ''],
    paint: { 'line-color': '#ffffff', 'line-width': ['interpolate', ['linear'], ['zoom'], 6, 1.5, 14, 4], 'line-emissive-strength': 1 } });
}
map.on('style.load', addLayers);

function repaint() {
  if (!map.getLayer('n-fill')) return;
  map.setPaintProperty('n-fill', 'fill-color', colorExpr());
  map.setPaintProperty('n-line', 'line-color', colorExpr());
  map.setFilter('n-sel', ['==', ['get', 'c'], st.sel?.c || '']);
}

// Hover + click
let hoverId = null;
const pop = new mapboxgl.Popup({ closeButton: false, closeOnClick: false, offset: 12, className: 'nb-pop' });
map.on('mousemove', 'n-fill', e => {
  const f = e.features[0]; if (!f) return;
  map.getCanvas().style.cursor = 'pointer';
  if (hoverId !== f.id) {
    if (hoverId != null) map.setFeatureState({ source: 'ew', sourceLayer: 'n', id: hoverId }, { hover: false });
    hoverId = f.id; map.setFeatureState({ source: 'ew', sourceLayer: 'n', id: hoverId }, { hover: true });
  }
  const s = score(f.properties);
  pop.setLngLat(e.lngLat).setHTML(`<b>${esc(f.properties.n)}</b><br>${s == null ? 'No data' : s.toFixed(1) + ' / 10'}`).addTo(map);
});
map.on('mouseleave', 'n-fill', () => {
  map.getCanvas().style.cursor = '';
  if (hoverId != null) map.setFeatureState({ source: 'ew', sourceLayer: 'n', id: hoverId }, { hover: false });
  hoverId = null; pop.remove();
});
map.on('click', 'n-fill', e => { const f = e.features[0]; if (f) select(f.properties); });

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
  if (p.s < 0) {
    html += `<p class="warn">No police data here. Greater Manchester Police have not published street-level crime figures to police.uk, so we can't score safety.</p>`;
  } else {
    const trend = p.pv ? Math.round((p.cr / p.pv - 1) * 100) : null;
    const types = String(p.t || '').split('|').filter(Boolean).map(x => x.split(':'));
    html += `<div class="row"><div class="lab"><span>Safety</span><span>${Math.round(p.s)} / 100</span></div>${bar(p.s, COL[band(p.s / 10)])}
      <p class="fact">${Number(p.rate).toFixed(0)} reported crimes per 1,000 residents in the last 12 months (${Number(p.cr).toLocaleString()} in total).
      Safer than ${Math.round(p.s)}% of neighbourhoods in England and Wales.${trend == null ? '' : ` ${trend <= 0 ? 'Down' : 'Up'} ${Math.abs(trend)}% on the year before.`}</p>
      ${types.length ? `<p class="fact">Most common: ${types.map(([k, v]) => `${esc(k)} (${Number(v).toLocaleString()})`).join(', ')}.</p>` : ''}</div>`;
    if (p.busy) html += `<p class="warn">Busy centre: few people live here but many visit, so crime per resident looks higher than it feels for someone living nearby.</p>`;
  }
  if (p.h < 0) {
    html += `<div class="row"><div class="lab"><span>Housing</span><span>not scored</span></div><p class="fact">Fewer than 5 home sales in the last 12 months${p.ps ? ` (${p.ps})` : ''}, so the score uses safety only.</p></div>`;
  } else {
    const hs = st.mode === 'afford' ? p.h : 100 - p.h;
    const pct = Math.round((p.p / p.lam - 1) * 100);
    html += `<div class="row"><div class="lab"><span>Housing</span><span>${Math.round(hs)} / 100</span></div>${bar(hs, COL[band(hs / 10)])}
      <p class="fact">Median sale price ${gbp(p.p)} from ${Number(p.ps).toLocaleString()} sales, ${Math.abs(pct)}% ${pct < 0 ? 'below' : 'above'} the ${esc(p.la)} median (${gbp(p.lam)}).</p></div>`;
  }
  $('pbody').innerHTML = html;
}
function select(p, fly) {
  st.sel = p; panel.classList.add('open'); spinning = false;
  if (fly) map.flyTo({ center: fly, zoom: Math.max(map.getZoom(), 12.5), padding: padding(), essential: true });
  render();
}
function padding() { return innerWidth >= 760 ? { right: 420, left: 0, top: 0, bottom: 0 } : { bottom: innerHeight * 0.55, top: 0, left: 0, right: 0 }; }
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
  if (b.dataset.c === 'uk') map.flyTo({ center: [-1.9, 52.6], zoom: 5.6, essential: true });
  else toast(`${b.textContent} is coming soon. England and Wales are live now.`);
});
$('style').textContent = st.sat ? 'Map' : 'Satellite';
$('style').onclick = () => {
  st.sat = !st.sat; save();
  $('style').textContent = st.sat ? 'Map' : 'Satellite';
  map.setStyle(st.sat ? STYLE.sat : STYLE.map, { config: { basemap: { lightPreset: 'night', showPointOfInterestLabels: false } } });
};

// ---------- Search: our neighbourhood names first, then Mapbox addresses ----------
let NAMES = [];
fetch('data/names.json').then(r => r.json()).then(d => { NAMES = d; }).catch(() => {});
const norm = s => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]/g, '');
let hits = [], hi = 0, seq = 0, timer;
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
  if (q.trim().length < 3 || !TOKEN) return;
  try {
    const u = `https://api.mapbox.com/search/geocode/v6/forward?q=${encodeURIComponent(q)}&country=gb&autocomplete=true&limit=5&access_token=${TOKEN}`;
    const d = await (await fetch(u)).json();
    if (my !== seq) return;
    const geo = (d.features || []).map(f => ({ label: f.properties.name, sub: f.properties.place_formatted || '', center: f.geometry.coordinates }));
    hits = [...local, ...geo].slice(0, 8); hi = 0; showSug();
    if (!hits.length) msg('No match. Try a full postcode like "NW3 1QE" or a street and town.');
  } catch (e) { if (!hits.length) msg('Search is offline right now. Try again in a moment.'); }
}
$('q').addEventListener('input', e => { msg(''); clearTimeout(timer); timer = setTimeout(() => lookup(e.target.value), 200); });
$('q').addEventListener('keydown', e => {
  if (!hits.length) return;
  if (e.key === 'ArrowDown') { hi = (hi + 1) % hits.length; showSug(); e.preventDefault(); }
  if (e.key === 'ArrowUp') { hi = (hi - 1 + hits.length) % hits.length; showSug(); e.preventDefault(); }
  if (e.key === 'Escape') { hits = []; showSug(); }
});
sug.addEventListener('pointerdown', e => { const li = e.target.closest('li'); if (li) { e.preventDefault(); pick(hits[+li.dataset.i]); } });
$('f').addEventListener('submit', e => { e.preventDefault(); if (hits[hi]) pick(hits[hi]); });
document.addEventListener('pointerdown', e => { if (!e.target.closest('form')) { hits = []; showSug(); } });

let pin;
function pick(h) {
  hits = []; showSug(); $('q').value = h.label; $('q').blur(); spinning = false;
  pin?.remove(); pin = new mapboxgl.Marker({ color: '#7cc4ff' }).setLngLat(h.center).addTo(map);
  map.flyTo({ center: h.center, zoom: 13, padding: padding(), essential: true });
  // once the map has arrived, find the neighbourhood under the point
  map.once('idle', () => {
    const f = map.queryRenderedFeatures(map.project(h.center), { layers: ['n-fill'] })[0];
    if (f) select(f.properties);
    else msg('That place is outside the areas we cover so far (England and Wales).');
  });
}
}
