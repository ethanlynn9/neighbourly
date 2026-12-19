"""Build Neighbourly's England & Wales layer.

Inputs (in RAW, downloaded by data/fetch_uk.sh):
  msoa/*.geojson     ONS MSOA 2021 boundaries (BFE, simplified ~10 m)
  msoa_names.csv     House of Commons Library neighbourhood names
  pop.xlsx           ONS mid-2025 MSOA population estimates
  crime_msoa.json    police.uk street crimes, Nov 2025 - Oct 2026, per MSOA (data/crime_uk.py)
  pp-2025.csv, pp-2026.csv  HM Land Registry price paid
  pc2msoa.json       ONS postcode -> MSOA best-fit lookup

Outputs: tiles/ew/{z}/{x}/{y}.pbf and data/names.json
Run:  python3 data/build_uk.py RAW_DIR
"""
import csv, json, glob, math, sys, os, statistics, subprocess, collections, bisect
import pandas as pd

RAW = sys.argv[1]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START, END = '2025-11-01', '2026-10-31'   # same 12 months as the crime data
MIN_SALES = 5

names = {r['msoa21cd']: r for r in csv.DictReader(open(f'{RAW}/msoa_names.csv', encoding='utf-8-sig'))}
p = pd.read_excel(f'{RAW}/pop.xlsx', 'Mid-2025 MSOA 2021', header=3)
pop = {k: int(v) for k, v in zip(p['MSOA 2021 Code'], p['Total'])}
crime = json.load(open(f'{RAW}/crime_msoa.json'))
pc = json.load(open(f'{RAW}/pc2msoa.json'))

# ---- house prices: standard market sales (category A) in the 12 months ----
prices = collections.defaultdict(list)
miss = 0
for f in ('pp-2025.csv', 'pp-2026.csv'):
    for r in csv.reader(open(f'{RAW}/{f}', encoding='utf-8')):
        date, cat, status = r[2][:10], r[14], r[15]
        if not (START <= date <= END) or cat != 'A' or status == 'D':
            continue
        m = pc.get(r[3].replace(' ', ''))
        if m: prices[m].append(int(r[1]))
        else: miss += 1
print('sales matched', sum(map(len, prices.values())), 'unmatched', miss)
la_sales = collections.defaultdict(list)
for m, v in prices.items():
    if m in names: la_sales[names[m]['localauthorityname']] += v
la_median = {k: statistics.median(v) for k, v in la_sales.items()}

# ---- safety: national percentile of crimes per 1,000 residents ----
rate = {m: c['crimes'] / pop[m] * 1000 for m, c in crime.items() if c and pop.get(m)}
ranked = sorted(rate.values())
p99 = ranked[int(len(ranked) * .99)]
def safety(r):  # share of neighbourhoods with a higher rate
    return 100 * (1 - bisect.bisect_left(ranked, r) / len(ranked))

feats, idx = [], []
for f in glob.glob(f'{RAW}/msoa/*.geojson'):
    for ft in json.load(open(f))['features']:
        m = ft['properties']['MSOA21CD']; nm = names[m]; c = crime.get(m)
        la = nm['localauthorityname']
        props = {'c': m, 'n': nm['msoa21hclnm'] or nm['msoa21nm'], 'la': la, 'pop': pop.get(m, 0)}
        if c and m in rate:
            props.update(cr=c['crimes'], pv=c['prev'] or 0, rate=round(rate[m], 1), s=round(safety(rate[m]), 1),
                         t='|'.join(f'{k}:{v}' for k, v in c['types']), busy=int(rate[m] > p99 and pop[m] < 12000))
        else:
            props.update(s=-1)
        v = prices.get(m, [])
        if len(v) >= MIN_SALES and la in la_median:
            med = statistics.median(v); r = med / la_median[la]
            props.update(p=int(med), ps=len(v), lam=int(la_median[la]), h=round(max(0, min(100, 50 - 72 * math.log(r))), 1))
        else:
            props.update(h=-1, ps=len(v))
        ft['properties'] = props; feats.append(ft)
        # label point for search: centre of the bounding box of the biggest ring
        rings = ft['geometry']['coordinates'] if ft['geometry']['type'] == 'Polygon' else max(ft['geometry']['coordinates'], key=lambda q: len(q[0]))
        xs = [q[0] for q in rings[0]]; ys = [q[1] for q in rings[0]]
        idx.append([m, props['n'], la, round((min(xs) + max(xs)) / 2, 5), round((min(ys) + max(ys)) / 2, 5)])

geo = f'{RAW}/ew.geojson'
json.dump({'type': 'FeatureCollection', 'features': feats}, open(geo, 'w'))
json.dump(sorted(idx, key=lambda x: x[1]), open(f'{ROOT}/data/names.json', 'w'), separators=(',', ':'))
out = f'{ROOT}/tiles/ew'
subprocess.run(['rm', '-rf', out], check=True); os.makedirs(os.path.dirname(out), exist_ok=True)
subprocess.run(['tippecanoe', '-e', out, '-l', 'n', '-Z4', '-z11', '--no-tile-compression', '--no-feature-limit',
                '--no-tile-size-limit', '--detect-shared-borders', '--coalesce-densest-as-needed', '--force', '-q', geo], check=True)
print('neighbourhoods', len(feats), 'scored safety', sum(f['properties']['s'] >= 0 for f in feats),
      'scored housing', sum(f['properties']['h'] >= 0 for f in feats))
