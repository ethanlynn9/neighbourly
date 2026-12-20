"""Build Neighbourly's Australia layer: one area per suburb or locality (ABS SAL, 2021).

Inputs in RAW:
  sal/SAL_2021_AUST_GDA2020.*        ABS suburb and locality borders (www.abs.gov.au, CC BY 4.0)
  lga/LGA_2024_AUST_GDA2020.*        ABS council (LGA) borders, used for the area name
  2021Census_G01_AUST_SAL.csv        ABS 2021 Census population by suburb
  nsw/SuburbData*.csv                NSW BOCSAR recorded crime by suburb, monthly (bocsar.nsw.gov.au, CC BY 4.0)
  sa_crime_*.csv                     SA Police crime by suburb, daily (data.sa.gov.au, CC BY 4.0)
  sah/lsg_stats_*.xlsx               SA Valuer-General median house sales by suburb, quarterly (data.sa.gov.au)

Safety: reported crimes per 1,000 residents in the latest 12 months, ranked against the other suburbs
in the same state (each state counts crime its own way, so states are not ranked against each other).
Housing (SA only so far): sales-weighted median house price over the last four quarters,
against the median for the same council.

Run: python3 data/build_au.py RAW
"""
import sys, os, re, math, csv, json, glob, bisect, datetime, statistics, subprocess, collections
import openpyxl, shapefile
from shapely.geometry import shape, mapping
from shapely.strtree import STRtree

RAW = sys.argv[1]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATES = {'1': 'NSW', '4': 'SA'}   # states with suburb crime figures we can download
STNAME = {'NSW': 'New South Wales', 'SA': 'South Australia'}
MINPOP = 100

def key(s):  # 'Abbotsford (NSW)' / 'ABBOTSFORD' -> 'abbotsford'
    return re.sub(r'[^a-z0-9]+', ' ', re.sub(r'\s*\(.*?\)', '', s).lower()).strip()
# NSW counts more kinds of offence than SA; keep only crimes against people and property in both
NSW_KEEP = {'Homicide', 'Assault', 'Sexual offences', 'Abduction and kidnapping', 'Robbery', 'Blackmail and extortion',
            'Intimidation, stalking and harassment', 'Coercive Control', 'Other offences against the person', 'Theft', 'Arson',
            'Malicious damage to property'}
def full(s):  # keep the council in brackets, which NSW uses to tell apart suburbs with the same name
    return re.sub(r'[^a-z0-9()]+', ' ', nice(s).lower()).strip()
def nice(s):  # 'Alison (Central Coast - NSW)' -> 'Alison (Central Coast)'; 'Abbotsford (NSW)' -> 'Abbotsford'
    s = re.sub(r'\s*\((NSW|SA)\)', '', s)
    return re.sub(r'\s*-\s*(NSW|SA)\)', ')', s)

# ---------- population ----------
pop = {r['SAL_CODE_2021'][3:]: int(r['Tot_P_P']) for r in csv.DictReader(open(f'{RAW}/2021Census_G01_AUST_SAL.csv'))}

# ---------- crime ----------
crime = {'NSW': {}, 'SA': {}}   # state -> key -> {now, prev, types Counter}
f = sorted(glob.glob(f'{RAW}/nsw/SuburbData*.csv'))[-1]
rd = csv.reader(open(f, encoding='utf-8-sig')); head = next(rd)
NSW_TO = head[-1]
for row in rd:
    if row[1] not in NSW_KEEP: continue
    v = [int(x or 0) for x in row[-24:]]
    c = crime['NSW'].setdefault(full(row[0]), {'now': 0, 'prev': 0, 't': collections.Counter()})
    n = sum(v[12:]); c['now'] += n; c['prev'] += sum(v[:12]); c['t'][row[1]] += n
dates, sa_rows = [], []
for f in glob.glob(f'{RAW}/sa_crime_*.csv'):
    for r in csv.DictReader(open(f, encoding='utf-8-sig')):
        if not r['Suburb - Incident']: continue
        d = datetime.datetime.strptime(r['Reported Date'], '%d/%m/%Y').date()
        dates.append(d); sa_rows.append((d, r['Suburb - Incident'], r['Offence Level 2 Description'], int(r['Offence count'] or 0)))
end = max(dates); y1 = end.replace(year=end.year - 1); y2 = end.replace(year=end.year - 2)
for d, sub, typ, n in sa_rows:
    if d <= y2: continue
    c = crime['SA'].setdefault(key(sub), {'now': 0, 'prev': 0, 't': collections.Counter()})
    if d > y1: c['now'] += n; c['t'][typ.capitalize()] += n
    else: c['prev'] += n
print('crime to', NSW_TO, '(NSW) and', end, '(SA);', {k: len(v) for k, v in crime.items()}, 'suburbs')

# ---------- SA house prices ----------
sales = collections.defaultdict(list)   # (council, key) -> [(n, median)]
for f in sorted(glob.glob(f'{RAW}/sah/*.xlsx')):
    for r in list(openpyxl.load_workbook(f, read_only=True).worksheets[0].iter_rows(values_only=True))[1:]:
        if r[1] and isinstance(r[4], (int, float)) and isinstance(r[5], (int, float)) and r[4] > 0:
            sales[key(r[1])].append((int(r[4]), float(r[5]), r[0]))

# ---------- councils ----------
lr = shapefile.Reader(glob.glob(f'{RAW}/lga/*.shp')[0])
lgas = [(rec['LGA_NAME24'], shape(s.__geo_interface__)) for rec, s in zip(lr.records(), lr.shapes()) if s.points]
tree = STRtree([g for _, g in lgas])
def council(g):  # the council the suburb overlaps most
    best = max(((lgas[i][1].intersection(g).area, i) for i in tree.query(g)), default=(0, None))
    return re.sub(r'\s*\((NSW|SA|C|DC|M|RC|T|A|S)\)$', '', lgas[best[1]][0]) if best[0] > 0 else None

# ---------- areas ----------
sr = shapefile.Reader(glob.glob(f'{RAW}/sal/*.shp')[0])
recs = [(rec, s) for rec, s in zip(sr.records(), sr.shapes()) if rec['STE_CODE21'] in STATES and s.points]
dup = collections.Counter((STATES[r['STE_CODE21']], key(r['SAL_NAME21'])) for r, _ in recs)
areas = []
for rec, s in recs:
    st = STATES[rec['STE_CODE21']]; k = key(rec['SAL_NAME21']); code = rec['SAL_CODE21']
    g = shape(s.__geo_interface__); pt = g.representative_point()
    c = crime[st].get(full(rec['SAL_NAME21'])) if st == 'NSW' else None
    if c is None and dup[(st, k)] == 1: c = crime[st].get(k)   # otherwise names used twice in a state can't be matched
    areas.append(dict(st=st, k=k, code=code, name=nice(rec['SAL_NAME21']), g=g, pt=pt, pop=pop.get(code, 0), c=c,
                      la=council(g.buffer(0))))
rates = collections.defaultdict(list)
for a in areas:
    if a['c'] and a['pop'] >= MINPOP: a['rate'] = a['c']['now'] / a['pop'] * 1000; rates[a['st']].append(a['rate'])
for v in rates.values(): v.sort()
# places too small for their own rate get an estimate: the median rate of the council's small towns and villages
# (100 to 2,000 residents, so neither a town centre nor highway crime in near-empty places skews it), else the whole council
pool = collections.defaultdict(list); whole = collections.defaultdict(lambda: [0, 0])
for a in areas:
    if not a['c'] or not a['la']: continue
    key2 = (a['st'], a['la'])
    whole[key2][0] += a['c']['now']; whole[key2][1] += a['pop']
    if MINPOP <= a['pop'] < 2000: pool[key2].append(a['c']['now'] / a['pop'] * 1000)
def estimate(a):
    key2 = (a['st'], a['la'])
    if len(pool.get(key2, [])) >= 3: return statistics.median(pool[key2]), 'small'   # the typical small place nearby
    n, ppl = whole.get(key2, (0, 0))
    return (n / ppl * 1000, 'council') if ppl >= 300 else (None, None)
p99 = {st: v[int(len(v) * 0.97)] for st, v in rates.items()}
# house prices: weighted median per suburb, then council medians
for a in areas:
    q = sales.get(a['k']) if a['st'] == 'SA' and dup[('SA', a['k'])] == 1 else None
    if q and sum(n for n, _, _ in q) >= 5:
        a['ps'] = sum(n for n, _, _ in q); a['p'] = round(sum(n * m for n, m, _ in q) / a['ps'] / 1000) * 1000
cmed = collections.defaultdict(list)
for a in areas:
    if 'p' in a: cmed[a['la']].extend([a['p']] * a['ps'])
cmed = {k: statistics.median(v) for k, v in cmed.items() if len(v) >= 20}

feats, idx, how = [], [], collections.Counter()
for a in areas:
    la = f"{a['la']}, {a['st']}" if a['la'] else STNAME[a['st']]
    props = {'k': 'au', 'c': 'AU' + a['code'], 'n': a['name'], 'la': la, 'st': a['st'], 'pop': a['pop']}
    if 'rate' in a:
        r, c = a['rate'], a['c']; v = rates[a['st']]
        props.update(cr=c['now'], pv=c['prev'], rate=round(r, 1), s=round(100 * (1 - bisect.bisect_left(v, r) / len(v)), 1),
                     t='|'.join(f'{k}:{n}' for k, n in c['t'].most_common(3) if n),
                     busy=int(r > p99[a['st']] and a['pop'] < 20000))
        how['scored'] += 1
    elif a['la'] and estimate(a)[0] is not None:
        r, m = estimate(a); v = rates[a['st']]
        props.update(rate=round(r, 1), s=round(100 * (1 - bisect.bisect_left(v, r) / len(v)), 1), m=m)
        how['estimate-' + m] += 1
    else:
        props['s'] = -1; props['why'] = 'few' if a['c'] and a['pop'] < MINPOP else 'dup' if dup[(a['st'], a['k'])] > 1 else 'none'
        how[props['why']] += 1
    lam = cmed.get(a['la'])
    if 'p' in a and lam:
        props.update(p=int(a['p']), ps=a['ps'], lam=int(lam), h=round(max(0, min(100, 50 - 72 * math.log(a['p'] / lam))), 1))
    else: props['h'] = -1
    feats.append({'type': 'Feature', 'properties': props, 'geometry': mapping(a['g'])})
    idx.append([props['c'], props['n'], la, round(a['pt'].x, 5), round(a['pt'].y, 5), a['pop']])
print('areas', len(feats), dict(how), 'housing', sum(f['properties']['h'] >= 0 for f in feats))

geo = f'{RAW}/au.geojson'
json.dump({'type': 'FeatureCollection', 'features': feats}, open(geo, 'w'))
json.dump(sorted(idx, key=lambda x: x[1]), open(f'{ROOT}/data/names_au.json', 'w'), separators=(',', ':'))
out = f'{ROOT}/tiles/au'
subprocess.run(['rm', '-rf', out], check=True)
subprocess.run(['tippecanoe', '-e', out, '-l', 'n', '-Z3', '-z10', '--no-tile-compression', '--no-feature-limit', '--no-tile-size-limit',
                '--detect-shared-borders', '--coalesce-densest-as-needed', '--simplification=4', '--force', '-q', geo], check=True)

# ---------- postcode search: postcode -> suburbs, most mesh blocks first (ABS allocation files) ----------
if os.path.exists(f'{RAW}/POA_2021_AUST.xlsx'):
    rows = lambda f: openpyxl.load_workbook(f, read_only=True).worksheets[0].iter_rows(values_only=True, min_row=2)
    mb_sal = {r[0]: r[1] for r in rows(f'{RAW}/SAL_2021_AUST.xlsx') if r[0]}
    ours = {a['code'] for a in areas}
    cnt = collections.defaultdict(collections.Counter)
    for r in rows(f'{RAW}/POA_2021_AUST.xlsx'):
        s = mb_sal.get(r[0])
        if s in ours and r[1] and r[1].isdigit(): cnt[r[1]][s] += 1
    pc = {p: ['AU' + s for s, _ in c.most_common(8)] for p, c in sorted(cnt.items())}
    json.dump(pc, open(f'{ROOT}/data/pc_au.json', 'w'), separators=(',', ':'))
    print('postcodes', len(pc))
