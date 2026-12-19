"""Build Neighbourly's Canada layer: one area per census subdivision (municipality).

Inputs in RAW (see data/fetch_ca.sh):
  csd.geojson, cma.geojson   Statistics Canada 2021 cartographic boundaries (geo.statcan.gc.ca)
  t351000xx/*.csv            Crime Severity Index by police service, tables 35-10-0061/63/64/186/187/188/189/190
  t98100257/98100257.csv     2021 Census owner-estimated dwelling value, CSDs of 5,000+ people

Safety: the 2025 Crime Severity Index of the police service for that municipality, ranked against
every Canadian police service (100 = lowest CSI). Matching, best first:
  1. a municipal police service with the same name in the same province   (exact)
  2. a regional service (e.g. Peel Region, or a Quebec MRC policed by the SQ) by census division (regional)
  3. the Census Metropolitan Area's CSI, for places inside a CMA           (metro average)
  4. the nearest rural RCMP/OPP detachment within 40 km in the province    (estimate)
  otherwise no data.
Housing: Statistics Canada's median owner-estimated dwelling value (2021 Census) against the province's median.

Run: python3 data/build_ca.py RAW
"""
import sys, os, re, json, math, bisect, unicodedata, subprocess
import pandas as pd
from shapely.geometry import shape

RAW = sys.argv[1]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PR = {'10': 'Newfoundland and Labrador', '11': 'Prince Edward Island', '12': 'Nova Scotia', '13': 'New Brunswick',
      '24': 'Quebec', '35': 'Ontario', '46': 'Manitoba', '47': 'Saskatchewan', '48': 'Alberta', '59': 'British Columbia',
      '60': 'Yukon', '61': 'Northwest Territories', '62': 'Nunavut'}
PRN = {v: k for k, v in PR.items()}

def norm(s):
    s = unicodedata.normalize('NFD', s).encode('ascii', 'ignore').decode().lower()
    s = re.sub(r'\b(city|town|village|municipality|district|county|regional|of|the|de|la|le|du)\b', ' ', s)
    return re.sub(r'[^a-z0-9]+', '', s)

# ---------- Crime Severity Index by police service ----------
tabs = ['35100061', '35100063', '35100064', '35100186', '35100187', '35100188', '35100189', '35100190']
d = pd.concat(pd.read_csv(f'{RAW}/t{t}/{t}.csv', low_memory=False) for t in tabs)
year = int(d.REF_DATE.max())
cur = d[(d.REF_DATE == year) & (d.Statistics == 'Crime severity index') & d.VALUE.notna()]
chg = d[(d.REF_DATE == year) & (d.Statistics == 'Percent change in crime severity index')].set_index('GEO')['VALUE'].to_dict()
services = []
for geo, val in zip(cur.GEO, cur.VALUE):
    m = re.match(r'^(.*?), (' + '|'.join(map(re.escape, PRN)) + r')(?:, (.*?))? \[\d+\]$', geo)
    if not m: continue
    name, prov, kind = m.group(1), m.group(2), (m.group(3) or '')
    if re.search(r'traffic|railway|airport|highway|First Nations|Akwesasne|Nation', geo, re.I): continue
    alt = re.findall(r'\(([^)]+)\)', name)
    services.append({'geo': geo, 'name': re.sub(r'\s*\(.*?\)', '', name), 'alt': alt, 'pr': PRN[prov],
                     'rural': 'rural' in kind, 'csi': float(val), 'chg': chg.get(geo)})
ranked = sorted(s['csi'] for s in services)
safety = lambda v: round(100 * (1 - bisect.bisect_left(ranked, v) / len(ranked)), 1)
cdname = json.load(open(f'{RAW}/cd.json'))
cd_by_name = {(k[:2], norm(v)): k for k, v in cdname.items()}
regional = {}
for s in services:
    if re.search(r'Region(al)?\b|Metropolitan Area', s['name']):
        key = norm(re.sub(r'\s*(Regional|Region|Metropolitan Area)\b.*$', '', s['name']))
        cd = cd_by_name.get((s['pr'], key))
        if cd: regional.setdefault(cd, s)
muni = {}
for s in services:
    if s['rural']: continue
    for n in [s['name']] + s['alt']:
        muni.setdefault((s['pr'], norm(n)), s)
print('regional', len(regional), 'police services', len(services), 'municipal', sum(not s['rural'] for s in services), 'year', year)

# CMA-level CSI (table 35-10-0026)
c26 = pd.read_csv(f'{RAW}/t35100026/35100026.csv', low_memory=False)
c26 = c26[(c26.REF_DATE == year) & (c26.Statistics == 'Crime severity index') & c26.VALUE.notna()]
cma_csi = {}
for geo, val in zip(c26.GEO, c26.VALUE):
    m = re.match(r'^(.*?), (.*?) \[(\d+)\]$', geo)
    if m: cma_csi[m.group(3)[-3:]] = (float(val), geo.split(' [')[0])

# ---------- Owner-estimated dwelling value (2021 Census) ----------
v = pd.read_csv(f'{RAW}/t98100257/98100257.csv', low_memory=False)
tot = [c for c in v.columns if 'Total - Structural' in c][0]
v = v[v['Age of primary household maintainer (9)'].str.startswith('Total') & v['Presence of mortgage payments (3)'].str.startswith('Total')
      & v['Number of bedrooms (6)'].str.startswith('Total') & (v['Statistics (3C)'] == 'Number of private households')]
med = v[v['Value (owner-estimated) of dwelling (16)'] == 'Median value of dwelling $']
value = dict(zip(med['DGUID'], pd.to_numeric(med[tot], errors='coerce')))
value = {k: x for k, x in value.items() if x == x and x > 0}
csd_value = {dg[-7:]: x for dg, x in value.items() if dg[4:9] == 'A0005' and x}
pr_value = {dg[-2:]: x for dg, x in value.items() if dg[4:9] == 'A0002' and x}

# ---------- Areas ----------
csd = json.load(open(f'{RAW}/csd.geojson'))['features']
cma = [(f['properties'], shape(f['geometry'])) for f in json.load(open(f'{RAW}/cma.geojson'))['features']]
pts = {}
for f in csd:
    try: pts[f['properties']['CSDUID']] = shape(f['geometry']).representative_point()
    except Exception: pass
# rural detachments placed at the municipality they are named after
rural = []
for s in services:
    if not s['rural']: continue
    for f in csd:
        p = f['properties']
        if p['PRUID'] == s['pr'] and norm(p['CSDNAME']) in {norm(s['name'])} | {norm(a) for a in s['alt']} and p['CSDUID'] in pts:
            rural.append((s, pts[p['CSDUID']])); break
def km(a, b): return math.hypot((a.x - b.x) * 111 * math.cos(math.radians(a.y)), (a.y - b.y) * 111)

feats, idx, how = [], [], {'exact': 0, 'regional': 0, 'metro': 0, 'estimate': 0, 'none': 0}
for f in csd:
    p = f['properties']; uid = p['CSDUID']; pt = pts.get(uid)
    props = {'k': 'ca', 'c': 'CA' + uid, 'n': p['CSDNAME'], 'la': PR[p['PRUID']]}
    s = muni.get((p['PRUID'], norm(p['CSDNAME'])))
    in_cma = next((cp for cp, g in cma if pt is not None and g.contains(pt)), None)
    if in_cma: props['la'] = f"{in_cma['CMANAME']}, {PR[p['PRUID']]}"
    if s:
        props.update(csi=s['csi'], s=safety(s['csi']), svc=s['geo'].split(' [')[0], m='exact')
        if s['chg'] is not None and s['chg'] == s['chg']: props['chg'] = s['chg']
    elif uid[:4] in regional:
        r = regional[uid[:4]]
        props.update(csi=r['csi'], s=safety(r['csi']), svc=r['geo'].split(' [')[0], m='regional')
        if r['chg'] is not None and r['chg'] == r['chg']: props['chg'] = r['chg']
    elif in_cma and in_cma['CMAUID'] in cma_csi:
        val, nm = cma_csi[in_cma['CMAUID']]
        props.update(csi=val, s=safety(val), svc=nm + ' metro area', m='metro')
    elif pt is not None:
        near = min(((km(pt, q), r) for r, q in rural if r['pr'] == p['PRUID']), default=(None, None), key=lambda x: x[0])
        if near[0] is not None and near[0] <= 40:
            props.update(csi=near[1]['csi'], s=safety(near[1]['csi']), svc=near[1]['geo'].split(' [')[0], m='estimate')
    if 's' not in props: props['s'] = -1; props['m'] = 'none'
    how[props['m']] += 1
    val = csd_value.get(uid); prv = pr_value.get(p['PRUID'])
    if val and prv:
        props.update(p=int(val), lam=int(prv), h=round(max(0, min(100, 50 - 72 * math.log(val / prv))), 1))
    else:
        props['h'] = -1
    f['properties'] = props; feats.append(f)
    if pt is not None: idx.append([props['c'], props['n'], props['la'], round(pt.x, 5), round(pt.y, 5)])
print('matching', how, 'housing', sum(f['properties']['h'] >= 0 for f in feats))

geo = f'{RAW}/ca.geojson'
json.dump({'type': 'FeatureCollection', 'features': feats}, open(geo, 'w'))
json.dump(sorted(idx, key=lambda x: x[1]), open(f'{ROOT}/data/names_ca.json', 'w'), separators=(',', ':'))
out = f'{ROOT}/tiles/ca'
subprocess.run(['rm', '-rf', out], check=True); os.makedirs(os.path.dirname(out), exist_ok=True)
subprocess.run(['tippecanoe', '-e', out, '-l', 'n', '-Z2', '-z8', '--no-tile-compression', '--no-feature-limit', '--no-tile-size-limit',
                '--detect-shared-borders', '--coalesce-densest-as-needed', '--force', '-q', geo], check=True)
