"""Build Neighbourly's own search files, so searching costs nothing and needs no outside service.

  data/pc/{OUTWARD}.json   UK postcodes, one file per outward code (e.g. SW1A.json):
                           {"m": [MSOA codes], "p": {"1AA": index into m, ...}}
  data/names_us.json       adds US cities and towns ("Austin, TX") and puts the city on each ZIP

Every names row is [code, name, area, lng, lat, population]; the population puts bigger places first.
data/names.json also gets one row per council area (code "LA:...") and Greater London.

Inputs: UK  pc2msoa.json from postcodes_uk.py (ONS postcode lookup), pop.json (ONS mid-2025 MSOA population)
        US  Census Bureau 2024 places (place/cb_2024_us_place_500k.shp), sub-est2024.csv (Census city population estimates)
        CA  t98100002/98100002.csv (Statistics Canada 2021 Census population by municipality)
Run: python3 data/build_search.py UK_RAW US_RAW CA_RAW
"""
import sys, os, json, collections, shapefile
from shapely.geometry import shape, Point
from shapely.strtree import STRtree

UK, US, CA = sys.argv[1], sys.argv[2], sys.argv[3]
import csv
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---- UK postcodes ----
pc = json.load(open(f'{UK}/pc2msoa.json'))
uk = [x[:5] for x in json.load(open(f'{ROOT}/data/names.json')) if not x[0].startswith('LA:')]
known = {r[0] for r in uk}
pop = json.load(open(f'{UK}/pop.json'))
las = collections.defaultdict(lambda: [0, 0, 0])
for x in uk:
    w = pop.get(x[0], 0); x.append(w); a = las[x[2]]; a[0] += w; a[1] += w * x[3]; a[2] += w * x[4]
country = lambda c: 'Wales' if c.startswith('W') else 'England'
lac = {x[2]: country(x[0]) for x in uk}
rows = [['LA:' + k, k, lac[k], round(a[1] / a[0], 5), round(a[2] / a[0], 5), a[0]] for k, a in las.items() if a[0]]
rows.append(['LA:London', 'London', 'England', -0.1276, 51.5072, 8_900_000])
json.dump(uk + rows, open(f'{ROOT}/data/names.json', 'w'), separators=(',', ':'))
print('UK names', len(uk), '+ council areas', len(rows))
groups = collections.defaultdict(dict)
for p, m in pc.items():
    if m in known: groups[p[:-3]][p[-3:]] = m
out = f'{ROOT}/data/pc'; os.makedirs(out, exist_ok=True)
for f in os.listdir(out): os.remove(f'{out}/{f}')
for ow, d in groups.items():
    ms = sorted(set(d.values())); ix = {m: i for i, m in enumerate(ms)}
    json.dump({'m': ms, 'p': {k: ix[v] for k, v in sorted(d.items())}}, open(f'{out}/{ow}.json', 'w'), separators=(',', ':'))
print('UK postcodes', sum(map(len, groups.values())), 'in', len(groups), 'files')

# ---- US places ----
FIPS = {'01':'AL','02':'AK','04':'AZ','05':'AR','06':'CA','08':'CO','09':'CT','10':'DE','11':'DC','12':'FL','13':'GA','15':'HI','16':'ID','17':'IL','18':'IN','19':'IA','20':'KS','21':'KY','22':'LA','23':'ME','24':'MD','25':'MA','26':'MI','27':'MN','28':'MS','29':'MO','30':'MT','31':'NE','32':'NV','33':'NH','34':'NJ','35':'NM','36':'NY','37':'NC','38':'ND','39':'OH','40':'OK','41':'OR','42':'PA','44':'RI','45':'SC','46':'SD','47':'TN','48':'TX','49':'UT','50':'VT','51':'VA','53':'WA','54':'WV','55':'WI','56':'WY'}
r = shapefile.Reader(f'{US}/place/cb_2024_us_place_500k.shp'); fl = [x[0] for x in r.fields[1:]]
geoms, labels, places = [], [], []
for sr in r.iterShapeRecords():
    a = dict(zip(fl, sr.record))
    if a['STATEFP'] not in FIPS: continue
    g = shape(sr.shape.__geo_interface__); st = FIPS[a['STATEFP']]
    pt = g.representative_point()
    geoms.append(g); labels.append(f"{a['NAME']}, {st}")
    # incorporated places first, then census-designated places; bigger first
    places.append((a['LSAD'] == '57', -g.area, ['USP' + a['GEOID'], a['NAME'], st, round(pt.x, 5), round(pt.y, 5)]))
tree = STRtree(geoms)
upop = {}
for r in csv.DictReader(open(f'{US}/sub-est2024.csv', encoding='latin-1')):
    if r['SUMLEV'] in ('162', '170'): upop['USP' + r['STATE'] + r['PLACE']] = int(r['POPESTIMATE2024'])
for t_ in places: t_[2].append(upop.get(t_[2][0], 0))
names = [x[:5] for x in json.load(open(f'{ROOT}/data/names_us.json')) if x[0].startswith('US') and not x[0].startswith('USP')]
for x in names:
    p = Point(x[3], x[4]); hit = [i for i in tree.query(p) if geoms[i].contains(p)]
    if not hit:   # rural ZIP: name it after the nearest town within about 20 km
        i = tree.nearest(p); hit = [i] if geoms[i].distance(p) < 0.2 else []
    x[2] = labels[hit[0]] if hit else 'United States'
    x.append(0)
places.sort(key=lambda t: t[:2])
json.dump(names + [t[2] for t in places], open(f'{ROOT}/data/names_us.json', 'w'), separators=(',', ':'))
print('US ZIPs', len(names), 'with a town', sum(x[2] != 'United States' for x in names), '| places', len(places))

# ---- Canada: population per municipality ----
cpop = {}
r = csv.reader(open(f'{CA}/t98100002/98100002.csv', encoding='utf-8-sig')); next(r)
for row_ in r:
    if len(row_) > 4 and row_[2].startswith('2021A0005') and row_[4]: cpop['CA' + row_[2][-7:]] = int(float(row_[4]))
ca = [x[:5] for x in json.load(open(f'{ROOT}/data/names_ca.json'))]
for x in ca: x.append(cpop.get(x[0], 0))
json.dump(ca, open(f'{ROOT}/data/names_ca.json', 'w'), separators=(',', ':'))
print('Canada names', len(ca), 'with population', sum(1 for x in ca if x[5]))
