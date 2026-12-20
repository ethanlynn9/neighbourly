// Neighbourly — map app
// Data: tiles/{ew,ca,us,au}/{z}/{x}/{y}.pbf (layer "n"), built by data/build_uk.py, build_ca.py, build_us.py, build_au.py
// Shared properties: k country ("ca"/"us"; England & Wales has none), c code, n name, la area, s safety, h housing, p, lam.
// Canada adds csi, chg, svc (police service), m (exact/regional/metro/estimate/none).
// USA adds city, cpop, vio, pro, rate, pv, cty.
// Australia (k "au") adds st (NSW/SA), pop, cr, pv, rate, t, busy, why (few/dup/none), and for SA p, ps, lam.
// England & Wales properties:
//   c code, n name, la council area, pop residents,
//   cr crimes in 12 months (null = no police data), pv crimes the year before,
//   rate crimes per 1,000 residents, s safety 0-100 (-1 = no data),
//   p median sale price, ps number of sales, lam council-area median price,
//   h housing score 0-100 for "cheaper is better" (-1 = too few sales),
//   t top crime types "Type:count|Type:count", busy 1 = city centre (few residents, many visitors)
// Map engine: MapLibre GL (free, open source), base map: OpenFreeMap (free, OpenStreetMap data)
import * as maplibregl from './vendor/maplibre/maplibre-gl.mjs';
{

const $ = id => document.getElementById(id);
const COL = { g: '#2ecc71', y: '#f4c430', r: '#e8453c', n: '#8a8f98' };
const WORD = { g: 'Great place to live', y: 'Okay — worth a closer look', r: 'Think twice', n: 'Not enough data yet' };
const esc = s => String(s ?? '').replace(/[&<>"']/g, m => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
const money = (v, sym = '£') => sym + (v >= 1e6 ? (v / 1e6).toFixed(2) + 'm' : Math.round(v / 1000) + 'k');
const gbp = v => money(v);

// ---------- Scoring (same maths in the map paint and the panel) ----------
let saved = {};
try { saved = JSON.parse(localStorage.getItem('nb-prefs') || '{}'); } catch (e) {}
const st = { w: saved.w ?? 60, mode: saved.mode || 'afford', sel: null };
const save = () => { try { localStorage.setItem('nb-prefs', JSON.stringify({ w: st.w, mode: st.mode })); } catch (e) {} };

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
// stars: drawn once on a canvas behind the map
{ const c = $('stars'), d = devicePixelRatio || 1, draw = () => {
    c.width = innerWidth * d; c.height = innerHeight * d; const g = c.getContext('2d');
    let s = 7; const r = () => (s = (s * 16807) % 2147483647) / 2147483647;   // same sky every time
    for (let i = 0; i < innerWidth * innerHeight / 2500; i++) {
      g.globalAlpha = 0.25 + r() * 0.75; g.fillStyle = r() < 0.15 ? '#cfe0ff' : '#fff';
      g.beginPath(); g.arc(r() * c.width, r() * c.height, (r() < 0.06 ? 1.4 : 0.7) * d, 0, 7); g.fill();
    } };
  draw(); addEventListener('resize', draw); }
const map = new maplibregl.Map({
  container: 'map',
  style: 'https://tiles.openfreemap.org/styles/dark',
  center: [-2.5, 30], zoom: innerWidth > 900 ? 1.9 : 1.2,
  attributionControl: { compact: false }
});
map.addControl(new maplibregl.NavigationControl({ showCompass: true }), 'bottom-right');

const SOURCES = [{ id: 'ew', min: 4, max: 11 }, { id: 'ca', min: 2, max: 8 }, { id: 'us', min: 3, max: 9 }, { id: 'au', min: 3, max: 10 }];
const FILLS = SOURCES.map(s => s.id + '-fill');
const base = location.href.replace(/[#?].*$/, '').replace(/[^/]*$/, '');
function addLayers() {
  map.setProjection({ type: 'globe' });
  // night-time colours: deep blue sea, slate land, roads a little lighter so streets stay readable
  const paint = (id, prop, v) => { if (map.getLayer(id)) map.setPaintProperty(id, prop, v); };
  paint('background', 'background-color', '#1a2130');
  paint('water', 'fill-color', '#0a1a35'); paint('waterway', 'line-color', '#0a1a35');
  paint('landuse_park', 'fill-color', '#1c2a2a'); paint('landcover_wood', 'fill-color', '#1c2a2a');
  paint('landcover_ice_shelf', 'fill-color', '#2b3446'); paint('landcover_glacier', 'fill-color', '#2b3446');
  paint('aeroway-area', 'fill-color', '#232b3b'); paint('aeroway-runway', 'line-color', '#3a4458'); paint('aeroway-taxiway', 'line-color', '#3a4458');
  paint('building', 'fill-color', '#232b3b');
  for (const l of map.getStyle().layers) if (l.type === 'symbol' && l.layout?.['text-field']) {
    paint(l.id, 'text-color', /water/.test(l.id) ? '#6f8fc4' : /^(place|label_country|label_city|label_state)/.test(l.id) ? '#e3e9f5' : '#aab4c8');
    paint(l.id, 'text-halo-color', '#0b1020'); paint(l.id, 'text-halo-width', 1.2);
  } paint('building', 'fill-outline-color', '#2c3547');
  for (const l of map.getStyle().layers) if (l.type === 'line' && /^(highway|road|tunnel|bridge)/.test(l.id) && !/casing/.test(l.id)) paint(l.id, 'line-color', '#3a4458');
  map.setSky({ 'sky-color': '#0b1a3a', 'horizon-color': '#245cdf', 'fog-color': '#0b1a3a', 'sky-horizon-blend': 0.5, 'horizon-fog-blend': 0.5, 'fog-ground-blend': 0.5, 'atmosphere-blend': ['interpolate', ['linear'], ['zoom'], 0, 1, 6, 0.6, 9, 0] });
  // put our shading under the place names so labels stay readable
  const label = map.getStyle().layers.find(l => l.type === 'symbol')?.id;
  for (const src of SOURCES) {
    const id = src.id;
    if (map.getSource(id)) continue;
    map.addSource(id, { type: 'vector', tiles: [base + `tiles/${id}/{z}/{x}/{y}.pbf`], minzoom: src.min, maxzoom: src.max, promoteId: 'c' });
    map.addLayer({ id: id + '-fill', type: 'fill', source: id, 'source-layer': 'n',
      paint: { 'fill-color': colorExpr(), 'fill-opacity': ['case', ['boolean', ['feature-state', 'hover'], false], 0.6, 0.38] } }, label);
    map.addLayer({ id: id + '-line', type: 'line', source: id, 'source-layer': 'n',
      paint: { 'line-color': colorExpr(), 'line-width': ['interpolate', ['linear'], ['zoom'], 4, 0.3, 10, 1.2, 14, 2.2], 'line-opacity': 0.9 } }, label);
    map.addLayer({ id: id + '-sel', type: 'line', source: id, 'source-layer': 'n',
      filter: ['==', ['get', 'c'], st.sel?.c || ''],
      paint: { 'line-color': '#ffffff', 'line-width': ['interpolate', ['linear'], ['zoom'], 4, 1.5, 14, 4] } });
  }
  // 3D buildings when zoomed into streets (heights from OpenStreetMap)
  if (!map.getLayer('buildings-3d')) map.addLayer({ id: 'buildings-3d', type: 'fill-extrusion', source: 'openmaptiles', 'source-layer': 'building', minzoom: 14.5,
    paint: { 'fill-extrusion-color': '#2a3346', 'fill-extrusion-opacity': 0.85,
      'fill-extrusion-height': ['interpolate', ['linear'], ['zoom'], 14.5, 0, 15.5, ['coalesce', ['get', 'render_height'], 8]],
      'fill-extrusion-base': ['coalesce', ['get', 'render_min_height'], 0] } }, label);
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
const pop = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 12, className: 'nb-pop' });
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
  map.on('click', layer, e => { if (map.getZoom() < 5) return; const f = e.features[0]; if (f) select(f.properties, null, [e.lngLat.lng, e.lngLat.lat]); });
}

// Zoomed out: a tap or click on the earth flies down to that spot
map.on('click', e => {
  const z = map.getZoom(); if (z >= 5) return;
  if (vacOn && map.getLayer('vac-dot') && map.queryRenderedFeatures(e.point, { layers: ['vac-dot'] }).length) return;
  spinning = false;
  map.flyTo({ center: e.lngLat, zoom: z < 3 ? 6 : 9, duration: 2200, essential: true });
});

// ---------- Shareable links: #area=CODE or #place=ID ----------
function setHash(h) { history.replaceState(null, '', h ? '#' + h : location.pathname + location.search); }
document.addEventListener('click', async e => {
  if (!e.target.closest('.share')) return;
  const title = document.querySelector(e.target.closest('#vpanel') ? '#vbody h2' : '#pbody h2')?.textContent || 'Neighbourly';
  const data = { title: `${title} on Neighbourly`, url: location.href };
  try { if (navigator.share) await navigator.share(data); else { await navigator.clipboard.writeText(location.href); toast('Link copied. Paste it anywhere to share.'); } } catch (err) {}
});
async function openFromHash() {
  const m = location.hash.match(/^#(area|place)=(.+)$/); if (!m) return;
  const id = decodeURIComponent(m[2]);
  if (m[1] === 'place') { setMode(true); const d = await loadVac(); openVac(d.find(r => r[0] === id), true); return; }
  if (vacOn) setMode(false);
  for (let i = 0; i < 50 && !BYCODE.has(id); i++) await new Promise(r => setTimeout(r, 200));   // wait for the names files
  const x = BYCODE.get(id); if (x) pick({ ...row(x), label: x[1] });
}
map.once('load', openFromHash);
addEventListener('hashchange', openFromHash);   // a shared link opened while the site is already open

// First visit: a short welcome card (once per device, never on a shared link)
try { if (!localStorage.getItem('nb-hello') && !location.hash) $('hello').hidden = false; } catch (e) {}
$('helloOk').onclick = () => { $('hello').hidden = true; try { localStorage.setItem('nb-hello', '1'); } catch (e) {} };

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
// a swing of more than half usually means the police changed how (or how fully) they reported, not real change
const trendTxt = (now, before) => !before ? '' : Math.abs(pct(now, before)) > 50 ? ' The count changed a lot from the year before, which usually means a change in how crimes were reported, so treat it with care.'
  : ` ${now <= before ? 'Down' : 'Up'} ${Math.abs(pct(now, before))}% on the year before.`;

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
  if (p.s < 0) return `<p class="warn">No police figures cover this ZIP yet: neither a city or town force nor the county sheriff reported to the FBI with numbers we can use.</p>`;
  const per = n => (n / p.cpop * 1000).toFixed(1);
  if (p.m === 'sheriff') return safeRow(p, `<p class="fact">${Number(p.rate).toFixed(1)} reported crimes per 1,000 residents in 2025 for the ${esc(p.city.replace(/, \w\w$/, ''))}'s area (${per(p.vio)} violent, ${per(p.pro)} property), covering about ${Number(p.cpop).toLocaleString()} people outside the towns with their own police.
      Safer than ${Math.round(p.s)}% of US police areas.${trendTxt(p.vio + p.pro, p.pv)}</p>
      <p class="fact">Countryside areas usually report less crime than cities, partly because there are fewer people and places to target.</p>`);
  return safeRow(p, `<p class="fact">${Number(p.rate).toFixed(0)} reported crimes per 1,000 residents in 2025 for ${esc(p.city)} (${per(p.vio)} violent, ${per(p.pro)} property).
      Safer than ${Math.round(p.s)}% of US police areas.${trendTxt(p.vio + p.pro, p.pv)}</p>
      <p class="fact">The figure is for the whole of ${esc(p.city)}, not just this ZIP.</p>`);
}
function housingUS(p) {
  if (p.h < 0) return noHouse('Zillow has no home value for this ZIP.');
  return houseRow(p, `<p class="fact">Typical home value ${money(p.p, '$')} (Zillow, Nov 2026), ${vs(p.p, p.lam)} the ${esc(p.cty)} median ZIP (${money(p.lam, '$')}).</p>`);
}

const AU_STATE = { NSW: 'New South Wales', SA: 'South Australia' };
const AU_SRC = { NSW: 'NSW Bureau of Crime Statistics and Research', SA: 'South Australia Police' };
function safetyAU(p) {
  if (p.s < 0) return `<p class="warn">${p.why === 'few' ? `Fewer than 100 people live here (${Number(p.pop).toLocaleString()}), too few to work out a fair crime rate.`
    : 'No police figures for this suburb, so we can\'t score safety.'}</p>`;
  if (p.m) return safeRow(p, `<p class="fact">Estimate: about ${Number(p.rate).toFixed(0)} reported crimes against people and property per 1,000 residents in the 12 months to September 2026,
      ${p.m === 'small' ? `the rate of a typical small town or village in ${esc(p.la.replace(/, \w+$/, ''))} council` : `for the whole of ${esc(p.la.replace(/, \w+$/, ''))} council`}.
      Safer than ${Math.round(p.s)}% of suburbs in ${AU_STATE[p.st]}.</p>
      <p class="fact">Source: ${AU_SRC[p.st]}.</p>`)
    + `<p class="warn">Only about ${Number(p.pop).toLocaleString()} people live here, too few for a fair rate of its own, so this is an estimate from the area around it.</p>`;
  const types = String(p.t || '').split('|').filter(Boolean).map(x => x.split(':'));
  return safeRow(p, `<p class="fact">${Number(p.rate).toFixed(0)} reported crimes against people and property per 1,000 residents in the 12 months to September 2026 (${Number(p.cr).toLocaleString()} in total).
      Safer than ${Math.round(p.s)}% of suburbs in ${AU_STATE[p.st]}.${trendTxt(p.cr, p.pv)}</p>
      ${types.length ? `<p class="fact">Most common: ${types.map(([k, v]) => `${esc(k)} (${Number(v).toLocaleString()})`).join(', ')}.</p>` : ''}
      <p class="fact">Source: ${AU_SRC[p.st]}. Each state counts crime its own way, so suburbs are only ranked against others in the same state.</p>`)
    + (p.busy ? `<p class="warn">Busy centre: few people live here but many visit, so crime per resident looks higher than it feels for someone living nearby.</p>` : '');
}
function housingAU(p) {
  if (p.h < 0) return noHouse(p.st === 'SA' ? 'Fewer than 5 house sales in the last year, or not in the Adelaide and regional sales list.'
    : 'House prices for New South Wales aren\'t in yet.');
  return houseRow(p, `<p class="fact">Median house sale price about ${money(p.p, 'A$')} from ${Number(p.ps).toLocaleString()} sales in the last four quarters, ${vs(p.p, p.lam)} the ${esc(p.la.replace(/, SA$/, ''))} council median (${money(p.lam, 'A$')}).</p>`);
}
const SAFETY = { ca: safetyCA, us: safetyUS, au: safetyAU }, HOUSING = { ca: housingCA, us: housingUS, au: housingAU };
const CUR = { us: '$', ca: 'C$', au: 'A$' };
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
  html += (SAFETY[p.k] || safetyEW)(p);
  html += (HOUSING[p.k] || housingEW)(p);
  if (st.cmp && st.cmp.c !== p.c) html += compareBox(st.cmp, p);
  html += `<div class="two"><button class="btn alt" id="cmp" type="button">${st.cmp && st.cmp.c === p.c ? 'Picked to compare' : st.cmp ? 'Compare with this instead' : 'Compare with another area'}</button>`
    + `<button class="btn alt share" type="button">Share</button></div><div id="about"></div>`;
  $('pbody').innerHTML = html;
  about(p, st.at);
}
// ---------- Compare two areas ----------
function compareBox(a, b) {
  const sc = x => score(x), hs = x => x.h < 0 ? null : st.mode === 'afford' ? x.h : 100 - x.h, sf = x => x.s < 0 ? null : x.s;
  const cell = (v, d = 0, k = 1) => v == null ? '<td>–</td>' : `<td><span class="pill" style="background:${COL[band(v / k)]}">${(+v).toFixed(d)}</span></td>`;
  const price = x => x.p ? money(x.p, CUR[x.k] || '£') : '–';
  return `<div class="cmp"><h3>Compared</h3><table><tr><th></th><th>${esc(a.n)}</th><th>${esc(b.n)}</th></tr>
    <tr><td>Score</td>${cell(sc(a), 1)}${cell(sc(b), 1)}</tr>
    <tr><td>Safety</td>${cell(sf(a), 0, 10)}${cell(sf(b), 0, 10)}</tr>
    <tr><td>Housing</td>${cell(hs(a), 0, 10)}${cell(hs(b), 0, 10)}</tr>
    <tr><td>Typical price</td><td>${price(a)}</td><td>${price(b)}</td></tr></table>
    <button class="linkish" id="cmpx" type="button">Stop comparing</button></div>`;
}
$('pbody').addEventListener('click', e => {
  if (e.target.id === 'cmpx') { st.cmp = null; render(); return; }
  if (e.target.id !== 'cmp' || !st.sel) return;
  st.cmp = st.sel; render(); toast('Now tap or search another area to compare.');
});

// "About this area": the nearest town's travel guide intro and the best places to visit nearby (from Vacation mode's data)
const km = (a, b) => { const r = Math.PI / 180, x = (b[0] - a[0]) * r * Math.cos((a[1] + b[1]) * r / 2), y = (b[1] - a[1]) * r; return 6371 * Math.hypot(x, y); };
const loadVac = () => VAC ? Promise.resolve(VAC) : (window._vacP ||= fetch('data/vacation.json').then(r => r.json()).then(d => (VAC = d)));
let aboutSeq = 0;
async function about(p, at) {
  const my = ++aboutSeq, el = () => my === aboutSeq && $('about');
  let html = p.pop ? `<p class="fact">About ${Number(p.pop).toLocaleString()} people live here (${p.k === 'au' ? 'ABS, 2021 Census' : 'ONS, mid-2025'}).</p>` : '';
  if (!at) { if (el()) el().innerHTML = html; return; }
  const d = await loadVac().catch(() => null); if (!d || !el()) return;
  const near = d.map(r => [r, km(at, [r[3], r[4]])]).filter(x => x[1] < 40).sort((a, b) => a[1] - b[1]);
  const town = near.find(x => x[1] < 12 && x[0][9] === 'city');
  if (town) {
    const g = await fetch(`data/vac/${encodeURIComponent(town[0][0])}.json`).then(r => r.json()).catch(() => null);
    if (!el()) return;
    if (g?.intro) html += `<h3>About ${esc(town[0][1])}</h3><p class="fact">${esc(g.intro)}</p><p class="small">From <a href="${esc(g.url)}" target="_blank" rel="noopener">Wikivoyage</a>, CC BY-SA 4.0.</p>`;
  }
  const best = near.slice().sort((a, b) => b[0][5] - a[0][5]).slice(0, 4);
  if (best.length) html += `<h3>Places to visit nearby</h3><ul class="nearby">${best.map(([r, k]) =>
    `<li data-id="${esc(r[0])}"><span class="pill" style="background:${COL[band(r[5] / 10)]}">${(r[5] / 10).toFixed(1)}</span><span class="n">${esc(r[1])}<small>${k < 1 ? 'right here' : Math.round(k) + ' km away'}</small></span></li>`).join('')}</ul>`;
  el().innerHTML = html;
}
$('pbody').addEventListener('click', e => { const li = e.target.closest('.nearby li[data-id]'); if (!li) return;
  const r = VAC.find(x => x[0] === li.dataset.id); setMode(true); openVac(r, true); });
function select(p, fly, at) {
  st.sel = p; st.at = at || fly || st.at; panel.classList.add('open'); document.body.classList.add('popen'); spinning = false; setHash('area=' + p.c);
  if (fly) map.flyTo({ center: fly, zoom: Math.max(map.getZoom(), 12.5), padding: padding(), essential: true });
  render();
}
function padding() { return innerWidth > 900 ? { right: 420, left: 0, top: 0, bottom: 0 } : { bottom: innerHeight * 0.55, top: 0, left: 0, right: 0 }; }
$('close').onclick = () => { panel.classList.remove('open'); document.body.classList.remove('popen'); st.sel = null; render(); setHash(''); };
$('w').addEventListener('input', e => { st.w = +e.target.value; save(); render(); });
$('pAfford').onclick = () => { st.mode = 'afford'; save(); render(); };
$('pPrest').onclick = () => { st.mode = 'prestige'; save(); render(); };

// ---------- Modes, countries, style ----------
let toastT;
function toast(t) { const el = $('toast'); el.textContent = t; el.style.display = 'block'; clearTimeout(toastT); toastT = setTimeout(() => el.style.display = 'none', 4000); }
// ---------- Vacation mode ----------
// data/vacation.json rows: [id, name, region, lng, lat, score 0-100, editions, sights, safety 0-100 or -1, kind]  (data/build_vac.py)
// data/vac/{id}.json: { intro, sights: [[name, text, see|do]], url }
// ---- Partner links: fill in an ID once a programme approves you, and every button using it starts earning ----
// booking:      Booking.com affiliate ID ("aid")
// getyourguide: GetYourGuide partner ID ("partner_id")
// stay22:       Stay22 affiliate ID ("aid"); when set, "Book a stay" goes through Stay22 instead of straight to Booking.com
//               (check the link format in your Stay22 dashboard when you get it)
const PARTNER = { booking: '', getyourguide: '', stay22: '' };
const stayLink = (name, region, lat, lng) => PARTNER.stay22
  ? `https://www.stay22.com/allez/roam?aid=${encodeURIComponent(PARTNER.stay22)}&address=${encodeURIComponent(`${name}, ${region}`)}&lat=${lat}&lng=${lng}`
  : `https://www.booking.com/searchresults.html?ss=${encodeURIComponent(`${name}, ${region}`)}${PARTNER.booking ? '&aid=' + encodeURIComponent(PARTNER.booking) : ''}`;
const toursLink = name => `https://www.getyourguide.com/s/?q=${encodeURIComponent(name)}${PARTNER.getyourguide ? '&partner_id=' + encodeURIComponent(PARTNER.getyourguide) : ''}`;
let VAC = null, vacOn = false;
const NB_LAYERS = SOURCES.flatMap(s => [s.id + '-fill', s.id + '-line', s.id + '-sel']);
const vpanel = $('vpanel'), KEY = $('key').innerHTML;
function setMode(vac) {
  vacOn = vac;
  $('mLive').setAttribute('aria-pressed', !vac); $('mVac').setAttribute('aria-pressed', vac);
  $('top').hidden = !vac;
  $('key').innerHTML = vac ? '<span><i style="background:var(--g)"></i>7–10 top place</span><span><i style="background:var(--y)"></i>4–6.9 worth a visit</span><span><i style="background:var(--r)"></i>0–3.9 quieter spot</span>' : KEY;
  $('q').placeholder = vac ? 'Search a city, town or park' : 'Postcode, ZIP code or town';
  panel.classList.remove('open'); vpanel.classList.remove('open'); document.body.classList.remove('vopen', 'popen'); st.sel = null; render(); pin?.remove();
  showVac();
  if (vac && !map.getSource('vac')) loadVac().then(() => { addVac(); showVac(); topList(); });
  if (vac) { spinning = false; topList(); }
}
function addVac() {
  if (!VAC || map.getSource('vac')) return;
  map.addSource('vac', { type: 'geojson', data: { type: 'FeatureCollection', features: VAC.map((r, i) => ({ type: 'Feature', id: i,
    geometry: { type: 'Point', coordinates: [r[3], r[4]] }, properties: { i, n: r[1], s: r[5], v: r[6] } })) } });
  const col = ['case', ['>=', ['get', 's'], 69.5], COL.g, ['>=', ['get', 's'], 39.5], COL.y, COL.r];
  map.addLayer({ id: 'vac-dot', type: 'circle', source: 'vac', layout: { 'circle-sort-key': ['get', 's'] },
    paint: { 'circle-color': col, 'circle-opacity': 0.85, 'circle-stroke-color': '#fff', 'circle-stroke-width': ['case', ['boolean', ['feature-state', 'hover'], false], 2.5, 0.8],
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 2, ['interpolate', ['linear'], ['get', 's'], 0, 1.5, 100, 5], 8, ['interpolate', ['linear'], ['get', 's'], 0, 4, 100, 11]] } });
  map.addLayer({ id: 'vac-label', type: 'symbol', source: 'vac', minzoom: 3,
    layout: { 'text-field': ['concat', ['get', 'n'], '  ', ['number-format', ['/', ['get', 's'], 10], { 'min-fraction-digits': 1, 'max-fraction-digits': 1 }]],
      'text-font': ['Noto Sans Regular'], 'text-size': 12, 'text-offset': [0, 1.1], 'text-anchor': 'top', 'symbol-sort-key': ['-', 100, ['get', 's']] },
    paint: { 'text-color': '#eef2fb', 'text-halo-color': '#0b1020', 'text-halo-width': 1.4 } });
}
function showVac() {
  for (const l of NB_LAYERS) if (map.getLayer(l)) map.setLayoutProperty(l, 'visibility', vacOn ? 'none' : 'visible');
  for (const l of ['vac-dot', 'vac-label']) if (map.getLayer(l)) map.setLayoutProperty(l, 'visibility', vacOn ? 'visible' : 'none');
}
map.on('style.load', () => { addVac(); showVac(); });
function topList() {
  if (!vacOn || !VAC) return;
  const b = map.getBounds(), z = map.getZoom();
  const inView = z < 2.5 ? VAC : VAC.filter(r => b.contains([r[3], r[4]]));
  const top = inView.slice().sort((a, b) => b[5] - a[5]).slice(0, 12);
  $('toplist').innerHTML = top.length ? top.map(r => `<li data-id="${esc(r[0])}"><span class="pill" style="background:${COL[band(r[5] / 10)]}">${(r[5] / 10).toFixed(1)}</span><span class="n">${esc(r[1])}<small>${esc(r[2])}</small></span></li>`).join('')
    : '<li class="small">No places here yet. Zoom out or move the map.</li>';
}
map.on('moveend', topList);
$('toplist').addEventListener('click', e => { const li = e.target.closest('li[data-id]'); if (li) openVac(VAC.find(r => r[0] === li.dataset.id), true); });
let vhover = null;
map.on('mousemove', 'vac-dot', e => { const f = e.features[0]; map.getCanvas().style.cursor = 'pointer';
  if (vhover !== null) map.setFeatureState({ source: 'vac', id: vhover }, { hover: false });
  vhover = f.id; map.setFeatureState({ source: 'vac', id: vhover }, { hover: true }); });
map.on('mouseleave', 'vac-dot', () => { map.getCanvas().style.cursor = ''; if (vhover !== null) map.setFeatureState({ source: 'vac', id: vhover }, { hover: false }); vhover = null; });
map.on('click', 'vac-dot', e => openVac(VAC[e.features[0].properties.i], true));
const KIND = { city: 'City or town', park: 'Park or nature area', rural: 'Countryside' };
async function openVac(r, fly) {
  if (!r) return;
  vpanel.classList.add('open'); document.body.classList.add('vopen'); spinning = false; setHash('place=' + r[0]);
  if (fly) map.flyTo({ center: [r[3], r[4]], zoom: Math.max(map.getZoom(), r[9] === 'park' ? 8 : 10), padding: padding(), essential: true });
  const s = r[5] / 10, b = band(s);
  const head = `<p class="where">${esc(r[2])} · ${KIND[r[9]] || 'Place'}</p><h2>${esc(r[1])}</h2>
    <div class="score"><div class="dial" style="background:${COL[b]}">${s.toFixed(1)}</div>
    <div class="verdict">${{ g: 'Top place to visit', y: 'Worth a visit', r: 'Quieter spot', n: '' }[b]}<small>out of 10, from how famous it is, things to do and safety</small></div></div>`;
  $('vbody').innerHTML = head + '<p class="fact">Loading the guide…</p>';
  const d = await fetch(`data/vac/${encodeURIComponent(r[0])}.json`).then(x => x.json()).catch(() => null);
  const ss = r[8] >= 0 ? `<div class="row"><div class="lab"><span>Safety</span><span>${Math.round(r[8])} / 100</span></div>${bar(r[8], COL[band(r[8] / 10)])}<p class="fact">The Neighbourly safety score for this area, from police records.${/England|Wales/.test(r[2]) ? ' It covers the whole council area, so busy tourist centres aren\'t judged on their few residents.' : ''}</p></div>`
    : `<div class="row"><div class="lab"><span>Safety</span><span>not scored</span></div><p class="fact">We don't have police figures here yet, so safety counts as average.</p></div>`;
  const book = stayLink(r[1], r[2], r[4], r[3]);
  $('vbody').innerHTML = head
    + `<div class="row"><div class="lab"><span>Known worldwide</span><span>${r[6]} Wikipedia-family editions</span></div></div>`
    + `<div class="row"><div class="lab"><span>Things to see and do</span><span>${r[7]} listed</span></div></div>` + ss
    + (d?.intro ? `<h3>Why go</h3><p class="fact">${esc(d.intro)}</p>` : '')
    + (d?.sights?.length ? `<h3>Top sights and things to do</h3><ul class="sights">${d.sights.map(([n, x]) => `<li><b>${esc(n)}</b>${x ? ' · ' + esc(x) : ''}</li>`).join('')}</ul>` : '')
    + `<a class="btn" href="${esc(book)}" target="_blank" rel="noopener sponsored">Book a stay in ${esc(r[1])}</a>`
    + `<a class="btn alt" href="${esc(toursLink(r[1]))}" target="_blank" rel="noopener sponsored">Find tours and things to do</a>`
    + (d?.url ? `<a class="btn alt" href="${esc(d.url)}" target="_blank" rel="noopener">Read the full travel guide</a>` : '')
    + `<button class="btn alt share" type="button">Share ${esc(r[1])}</button>`
    + `<h3>Reviews</h3><p class="fact">Reviews from Neighbourly travellers are coming soon.</p>`
    + `<p class="small">Guide text from <a href="${esc(d?.url || 'https://en.wikivoyage.org/')}" target="_blank" rel="noopener">Wikivoyage</a>, CC BY-SA 4.0, shortened.</p>`;
}
$('vclose').onclick = () => { vpanel.classList.remove('open'); document.body.classList.remove('vopen'); setHash(''); };
$('mVac').onclick = () => { if (!vacOn) setMode(true); };
$('mLive').onclick = () => { if (vacOn) setMode(false); };
$('countries').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  spinning = false;
  const go = { uk: [[-1.9, 52.6], 5.6], ca: [[-96, 57], 2.8], us: [[-98, 39], 3.4], au: [[144, -33], 4.2] }[b.dataset.c];
  if (go) map.flyTo({ center: go[0], zoom: go[1], essential: true });
  else toast(`${b.textContent.replace(' · soon', '')} is coming soon.`);
});

// ---------- Search: all on our own files, so it is free and private ----------
// names*.json rows: [code, name, area, lng, lat, population]; data/pc/{OUTWARD}.json for UK postcodes
let NAMES = [], BYCODE = new Map();
for (const f of ['names', 'names_ca', 'names_us', 'names_au']) fetch(`data/${f}.json`).then(r => r.json()).then(d => {
  NAMES = NAMES.concat(d); for (const x of d) BYCODE.set(x[0], x);
}).catch(() => {});
const norm = s => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]/g, '');
const town = c => c.startsWith('USP') || c.startsWith('LA:');   // a whole town, not one of our areas
const row = x => ({ label: x[1], sub: x[0].startsWith('USP') ? `${x[2]}, USA` : x[0].startsWith('LA:') ? `${x[2]}, UK` : x[2], center: [x[3], x[4]], code: town(x[0]) ? null : x[0], town: town(x[0]) });
const PC = new Map();   // outward code -> promise of its file
const pcFile = ow => { if (!PC.has(ow)) PC.set(ow, fetch(`data/pc/${ow}.json`).then(r => r.ok ? r.json() : null).catch(() => null)); return PC.get(ow); };
let hits = [], hi = 0, seq = 0, timer, goNow = false;
const sug = $('sug');
function showSug() {
  sug.style.display = hits.length ? 'block' : 'none';
  sug.innerHTML = hits.map((h, i) => `<li role="option" class="${i === hi ? 'on' : ''}" data-i="${i}"><span>${esc(h.label)}</span><small>${esc(h.sub)}</small></li>`).join('');
}
function msg(t) { $('msg').textContent = t; }
async function find(q) {
  const raw = q.trim().toUpperCase().replace(/\s+/g, ' '), n = norm(q);
  // UK postcode, whole ("SW1A 1AA") or just the first half ("SW1A")
  const uk = raw.replace(/ /g, '').match(/^([A-Z]{1,2}\d[A-Z\d]?)(\d[A-Z]{2})?$/);
  if (uk) {
    const f = await pcFile(uk[1]);
    if (f && uk[2]) { const i = f.p[uk[2]]; const x = i != null && BYCODE.get(f.m[i]);
      return x ? [{ ...row(x), label: `${uk[1]} ${uk[2]}`, sub: `${x[1]}, ${x[2]}` }] : { none: "We couldn't find that postcode. Check it, or try the first half (like SW1A)." }; }
    if (f) return f.m.map(c => BYCODE.get(c)).filter(Boolean).slice(0, 8).map(x => ({ ...row(x), sub: `${uk[1]} · ${x[2]}` }));
    if (/^(AB|DD|DG|EH|FK|G|HS|IV|KA|KW|KY|ML|PA|PH|TD|ZE|BT)\d/.test(raw)) return { none: 'Scotland and Northern Ireland are coming soon.' };
  }
  // US ZIP
  if (/^\d{5}$/.test(n)) { const x = BYCODE.get('US' + n); return x ? [{ ...row(x), sub: `ZIP code · ${x[2]}` }] : { none: "We don't have that ZIP code." }; }
  // Canadian postal code: no free national list yet, so ask for the town
  if (/^[a-z]\d[a-z](\d[a-z]\d)?$/.test(n)) return { none: "Canadian postal codes aren't searchable yet. Type the town or city name instead." };
  // Australian postcode (NSW and SA so far): suburbs in it, biggest first
  if (/^\d{4}$/.test(n)) {
    const d = await (window._pcAU ||= fetch('data/pc_au.json').then(r => r.json()).catch(() => ({})));
    const m = (d[n] || []).map(c => BYCODE.get(c)).filter(Boolean).map(x => ({ ...row(x), sub: `${n} · ${x[2]}` }));
    return m.length ? m : { none: /^[25]/.test(n) ? "We couldn't find that postcode." : 'Only New South Wales and South Australia postcodes so far. Try the suburb name.' };
  }
  if (n.length < 2) return [];
  if (vacOn && VAC) {
    const v = VAC.filter(x => norm(x[1]).includes(n)).sort((a, b) => (norm(b[1]) === n) - (norm(a[1]) === n) || (norm(b[1]).startsWith(n)) - (norm(a[1]).startsWith(n)) || b[5] - a[5]).slice(0, 8)
      .map(x => ({ label: x[1], sub: `${x[2]} · ${(x[5] / 10).toFixed(1)}`, center: [x[3], x[4]], vac: x }));
    if (v.length) return v;
  }
  // names: exact, then starts with, then a word starts with, then contains
  const w = q.trim().toLowerCase();
  const rank = x => { const t = norm(x[1]); return t === n ? 0 : t.startsWith(n) ? 1 : x[1].toLowerCase().split(/[^a-z0-9]+/).some(s => s.startsWith(w)) ? 2 : 3; };
  const m = NAMES.filter(x => norm(x[1]).includes(n) || norm(x[2]) === n).sort((a, b) => rank(a) - rank(b) || (b[5] || 0) - (a[5] || 0)).slice(0, 8).map(row);
  return m.length ? m : { none: 'No match. Try a postcode, ZIP code or town name.' };
}
async function lookup(q) {
  const my = ++seq, r = await find(q);
  if (my !== seq) return;
  hits = Array.isArray(r) ? r : []; hi = 0; showSug();
  if (!Array.isArray(r)) msg(r.none);
  if (goNow && hits.length) pick(hits[0]);
  goNow = false;
}
$('q').addEventListener('input', e => { msg(''); goNow = false; clearTimeout(timer); timer = setTimeout(() => { timer = null; lookup(e.target.value); }, 150); });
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
  if (h.vac) { seq++; clearTimeout(timer); timer = null; goNow = false; hits = []; showSug(); $('q').value = h.label; $('q').blur(); return openVac(h.vac, true); }
  seq++; clearTimeout(timer); timer = null; goNow = false; hits = []; showSug(); $('q').value = h.label; $('q').blur(); spinning = false;
  pin?.remove(); pin = new maplibregl.Marker({ color: '#7cc4ff' }).setLngLat(h.center).addTo(map);
  map.flyTo({ center: h.center, zoom: h.town ? 11 : 13, padding: padding(), essential: true });
  if (vacOn) return;   // vacation mode: just go there and let the top list update
  // once the map has arrived, find the neighbourhood under the point
  map.once('idle', () => {
    const layers = FILLS.filter(l => map.getLayer(l));
    const byCode = h.code && map.queryRenderedFeatures({ layers, filter: ['==', ['get', 'c'], h.code] })[0];
    const f = byCode || map.queryRenderedFeatures(map.project(h.center), { layers })[0];
    if (f) select(f.properties, null, h.center);
    else msg('That place is outside the areas we cover so far: England, Wales, Canada and the USA.');
  });
}
}
