"""Build Neighbourly's USA layer: one area per ZIP code (Census ZCTA).

Inputs in RAW:
  zcta/cb_2020_us_zcta520_500k.shp   Census Bureau ZIP Code Tabulation Areas
  place/, cousub/, county/            Census Bureau 2024 places, county subdivisions and counties
  okle/  okle24/                     FBI Crime in the United States 2025 and 2024, Table 8 (offenses by city)
  zhvi_zip.csv                       Zillow Home Value Index by ZIP (typical home value, smoothed, seasonally adjusted)

Safety: violent + property crimes per 1,000 residents reported by the police force for the city,
town or township the ZIP's centre falls in (or a city-county force such as Las Vegas Metro), ranked
against every reporting US force (100 = lowest rate). ZIPs policed only by a county sheriff show no
data: unless the county sheriff reports to the FBI (Table 10); then the sheriff's crimes are divided by the
county's population outside the cities and townships that have their own force (Census 2024 estimates, sub-est2024.csv).
Housing: the ZIP's Zillow typical home value against the median ZIP in the same county.

Run: python3 data/build_us.py RAW
"""
import sys, os, re, csv, json, math, bisect, statistics, subprocess, unicodedata, collections
import pandas as pd, shapefile
from shapely.geometry import shape
from shapely.strtree import STRtree

RAW = sys.argv[1]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIPS = {'01':'AL','02':'AK','04':'AZ','05':'AR','06':'CA','08':'CO','09':'CT','10':'DE','11':'DC','12':'FL','13':'GA','15':'HI','16':'ID','17':'IL','18':'IN','19':'IA','20':'KS','21':'KY','22':'LA','23':'ME','24':'MD','25':'MA','26':'MI','27':'MN','28':'MS','29':'MO','30':'MT','31':'NE','32':'NV','33':'NH','34':'NJ','35':'NM','36':'NY','37':'NC','38':'ND','39':'OH','40':'OK','41':'OR','42':'PA','44':'RI','45':'SC','46':'SD','47':'TN','48':'TX','49':'UT','50':'VT','51':'VA','53':'WA','54':'WV','55':'WI','56':'WY'}
STATES = {'ALABAMA':'AL','ALASKA':'AK','ARIZONA':'AZ','ARKANSAS':'AR','CALIFORNIA':'CA','COLORADO':'CO','CONNECTICUT':'CT','DELAWARE':'DE','DISTRICT OF COLUMBIA':'DC','FLORIDA':'FL','GEORGIA':'GA','HAWAII':'HI','IDAHO':'ID','ILLINOIS':'IL','INDIANA':'IN','IOWA':'IA','KANSAS':'KS','KENTUCKY':'KY','LOUISIANA':'LA','MAINE':'ME','MARYLAND':'MD','MASSACHUSETTS':'MA','MICHIGAN':'MI','MINNESOTA':'MN','MISSISSIPPI':'MS','MISSOURI':'MO','MONTANA':'MT','NEBRASKA':'NE','NEVADA':'NV','NEW HAMPSHIRE':'NH','NEW JERSEY':'NJ','NEW MEXICO':'NM','NEW YORK':'NY','NORTH CAROLINA':'NC','NORTH DAKOTA':'ND','OHIO':'OH','OKLAHOMA':'OK','OREGON':'OR','PENNSYLVANIA':'PA','RHODE ISLAND':'RI','SOUTH CAROLINA':'SC','SOUTH DAKOTA':'SD','TENNESSEE':'TN','TEXAS':'TX','UTAH':'UT','VERMONT':'VT','VIRGINIA':'VA','WASHINGTON':'WA','WEST VIRGINIA':'WV','WISCONSIN':'WI','WYOMING':'WY'}

def norm(s):
    s = unicodedata.normalize('NFD', str(s)).encode('ascii', 'ignore').decode().lower()
    s = re.sub(r'\d+$', '', s.strip())                       # FBI footnote markers
    s = re.sub(r'\b(city|town|village|borough|township|of|the)\b', ' ', s)
    s = s.replace('saint ', 'st ').replace('st. ', 'st ')
    return re.sub(r'[^a-z0-9]+', '', s)

def table8(path):
    d = pd.read_excel(path, header=3)
    d.columns = ['state', 'city', 'pop', 'violent'] + list(d.columns[4:8]) + ['property'] + list(d.columns[9:])
    d['state'] = d['state'].ffill()
    out = {}
    for r in d.itertuples():
        st = STATES.get(re.sub(r'\d+$', '', str(r.state)).strip().upper())
        if not st or pd.isna(r.city) or pd.isna(r.pop) or pd.isna(r.violent) or pd.isna(r.property) or r.pop < 1000: continue
        out[(st, norm(r.city))] = (re.sub(r'\d+$', '', str(r.city)).strip(), int(r.pop), int(r.violent), int(r.property))
    return out

cur = table8(f'{RAW}/okle/CIUS_Table_8_Offenses_Known_to_Law_Enforcement_by_State_by_City_2025.xlsx')
prev = table8(f'{RAW}/okle24/CIUS_Table_8_Offenses_Known_to_Law_Enforcement_by_State_by_City_2024.xlsx')
rate = {k: (v[2] + v[3]) / v[1] * 1000 for k, v in cur.items()}
ranked = sorted(rate.values())
safety = lambda r: round(100 * (1 - bisect.bisect_left(ranked, r) / len(ranked)), 1)
print('reporting cities', len(cur))

# ---- where each reporting police force works ----
# 1. incorporated places (CDPs have no police of their own)
# 2. townships / towns (county subdivisions), e.g. "Hamilton Township, Mercer County"
# 3. city-county forces that police a whole county outside its other towns
COUNTY_FORCES = {('NV', 'lasvegasmetropolitanpolicedepartment'): ['Clark'], ('KY', 'louisvillemetro'): ['Jefferson'],
                 ('TN', 'metropolitannashvillepolicedepartment'): ['Davidson'], ('NC', 'charlottemecklenburg'): ['Mecklenburg'],
                 ('GA', 'athensclarkecounty'): ['Clarke'], ('HI', 'honolulu'): ['Honolulu'], ('NJ', 'camdencountypolicedepartment'): []}
ALIAS = {('NJ', 'camdencountypolicedepartment'): ('NJ', 'camden')}
def layer(path):
    r = shapefile.Reader(path); f = [x[0] for x in r.fields[1:]]
    for sr in r.iterShapeRecords(): yield dict(zip(f, sr.record)), sr.shape
pg, pk = [], []
for a, shp in layer(f'{RAW}/place/cb_2024_us_place_500k.shp'):
    if a['LSAD'] == '57' or a['STATEFP'] not in FIPS: continue
    k = (FIPS[a['STATEFP']], norm(a['NAME']))
    k = next((fk for fk, ak in ALIAS.items() if ak == k), k)
    if k in cur: pg.append(shape(shp.__geo_interface__)); pk.append(k)
used = set(pk)
# townships: FBI writes "X Township, Y County" when the name repeats in the state, else just "X"
want = {}
for k, v in cur.items():
    if k in used: continue
    m = re.match(r'^(.*?)(?: Township)?, (.*) County$', v[0])
    if m: want[(k[0], norm(m.group(1)), norm(m.group(2)))] = k
    else: want[(k[0], k[1], None)] = k
cg, ck = [], []
for a, shp in layer(f'{RAW}/cousub/cb_2024_us_cousub_500k.shp'):
    if a['STATEFP'] not in FIPS or a['LSAD'] in ('22', '00'): continue   # skip census county divisions
    st = FIPS[a['STATEFP']]; county = norm(a['NAMELSADCO'].replace(' County', ''))
    k = want.get((st, norm(a['NAME']), county)) or want.get((st, norm(a['NAME']), None))
    if k: cg.append(shape(shp.__geo_interface__)); ck.append(k); used.add(k)
# ---- county sheriffs (FBI Table 10) for the areas no city or township force covers ----
# Table 10 gives a sheriff's crimes but no population, so the population is the county's (Census 2024 estimate)
# minus every city and township inside it that has its own reporting force on the map.
cnorm = lambda s: re.sub(r'[^a-z0-9]', '', re.sub(r'\d+$', '', unicodedata.normalize('NFD', str(s)).encode('ascii', 'ignore').decode().lower().strip()).replace('county', '').replace('parish', '').replace('saint', 'st'))
def table10(path):
    d = pd.read_excel(path, header=4)
    d.columns = ['state', 'metro', 'county', 'violent'] + list(d.columns[4:8]) + ['property'] + list(d.columns[9:])
    d['state'] = d['state'].ffill(); out = {}
    for r in d.itertuples():
        st = STATES.get(re.sub(r'\d+$', '', str(r.state)).strip().upper())
        if st and not pd.isna(r.county) and not pd.isna(r.violent) and not pd.isna(r.property):
            k = (st, cnorm(r.county)); v = out.get(k, (0, 0)); out[k] = (v[0] + int(r.violent), v[1] + int(r.property))
    return out
sher = table10(f'{RAW}/okle/CIUS_Table_10_Offenses_Known_to_Law_Enforcement_by_State_by_Metropolitan_and_Nonmetropolitan_Counties_2025.xlsx')
sher_prev = table10(f'{RAW}/okle24/CIUS_Table_10_Offenses_Known_to_Law_Enforcement_by_State_by_Metropolitan_and_Nonmetropolitan_Counties_2024.xlsx')
cpop, covered = {}, collections.Counter()
for r in csv.DictReader(open(f'{RAW}/sub-est2024.csv', encoding='latin-1')):
    if r['STATE'] not in FIPS: continue
    st = FIPS[r['STATE']]; p = int(r['POPESTIMATE2024'])
    if r['SUMLEV'] == '050': cpop[r['STATE'] + r['COUNTY']] = (st, cnorm(r['NAME']), r['NAME'], p)
    elif r['SUMLEV'] in ('157', '061') and (st, norm(r['NAME'])) in used: covered[r['STATE'] + r['COUNTY']] += p
sheriff = {}
for geoid, (st, cn, nm, p) in cpop.items():
    up = p - covered[geoid]
    if (st, cn) in sher and up >= 1000:
        v, pr = sher[(st, cn)]; sheriff[geoid] = (f'{nm} Sheriff, {st}', up, v, pr, (v + pr) / up * 1000, sum(sher_prev.get((st, cn), (0, 0))) or None)
print('county sheriffs with a usable population', len(sheriff))
kg, kk, sg, sk = [], [], [], []
for a, shp in layer(f'{RAW}/county/cb_2024_us_county_500k.shp'):
    if a['STATEFP'] not in FIPS: continue
    if a['GEOID'] in sheriff: sg.append(shape(shp.__geo_interface__)); sk.append(a['GEOID'])
    for k, counties in COUNTY_FORCES.items():
        if k in cur and FIPS[a['STATEFP']] == k[0] and a['NAME'] in counties:
            kg.append(shape(shp.__geo_interface__)); kk.append(k); used.add(k)
trees = [(STRtree(g), g, k) for g, k in ((pg, pk), (cg, ck), (kg, kk)) if g]
stree = STRtree(sg)
def sheriff_at(pt):
    for i in stree.query(pt):
        if sg[i].contains(pt): return sheriff[sk[i]]
def force_at(pt):
    for tree, g, k in trees:
        for i in tree.query(pt):
            if g[i].contains(pt): return k[i]
print('police forces placed on the map', len(used), 'of', len(cur))

# ---- Zillow ----
z = pd.read_csv(f'{RAW}/zhvi_zip.csv', dtype={'RegionName': str})
last = z.columns[-1]
z = z[z[last].notna()]
zip_val = {}
for rn, val, city, st, county in zip(z.RegionName, z[last], z.City, z.State, z.CountyName):
    zip_val[str(rn).zfill(5)] = (float(val), city, st, county)
by_county = collections.defaultdict(list)
for v, city, st, county in zip_val.values(): by_county[(st, county)].append(v)
county_med = {k: statistics.median(v) for k, v in by_county.items()}
print('zillow month', last, 'zips', len(zip_val))

# ---- ZCTAs ----
zr = shapefile.Reader(f'{RAW}/zcta/cb_2020_us_zcta520_500k.shp')
zf = [f[0] for f in zr.fields[1:]]
feats, idx, n_crime, n_house, n_sheriff = [], [], 0, 0, 0
for sr in zr.iterShapeRecords():
    a = dict(zip(zf, sr.record)); zc = a['ZCTA5CE20']
    gj = sr.shape.__geo_interface__; g = shape(gj); pt = g.representative_point()
    props = {'k': 'us', 'c': 'US' + zc, 'n': 'ZIP ' + zc}
    zv = zip_val.get(zc)
    if zv: props['la'] = f'{zv[1]}, {zv[2]}' if isinstance(zv[1], str) else zv[2]
    hit = force_at(pt)
    if hit:
        nm, pop, vio, pro = cur[hit]
        props.update(city=f'{nm}, {hit[0]}', cpop=pop, vio=vio, pro=pro, rate=round(rate[hit], 1), s=safety(rate[hit]))
        props.setdefault('la', f'{nm}, {hit[0]}')
        if hit in prev: props['pv'] = prev[hit][2] + prev[hit][3]
        n_crime += 1
    elif (sh := sheriff_at(pt)):
        nm, pop, vio, pro, r_, pv = sh
        props.update(city=nm, cpop=pop, vio=vio, pro=pro, rate=round(r_, 1), s=safety(r_), m='sheriff')
        if pv: props['pv'] = pv
        props.setdefault('la', nm.replace(' Sheriff', '')); n_crime += 1; n_sheriff += 1
    else:
        props['s'] = -1
    if zv and (zv[2], zv[3]) in county_med:
        med = county_med[(zv[2], zv[3])]
        props.update(p=int(zv[0]), lam=int(med), cty=f'{zv[3]}, {zv[2]}', h=round(max(0, min(100, 50 - 72 * math.log(zv[0] / med))), 1)); n_house += 1
    else:
        props['h'] = -1
    props.setdefault('la', 'United States')
    feats.append({'type': 'Feature', 'geometry': gj, 'properties': props})
    idx.append([props['c'], zc, props['la'], round(pt.x, 5), round(pt.y, 5)])
print('zips', len(feats), 'with crime', n_crime, 'of which county sheriff', n_sheriff, 'with housing', n_house)

geo = f'{RAW}/us.geojson'
json.dump({'type': 'FeatureCollection', 'features': feats}, open(geo, 'w'))
json.dump(sorted(idx, key=lambda x: x[1]), open(f'{ROOT}/data/names_us.json', 'w'), separators=(',', ':'))
out = f'{ROOT}/tiles/us'
subprocess.run(['rm', '-rf', out], check=True); os.makedirs(os.path.dirname(out), exist_ok=True)
subprocess.run(['tippecanoe', '-e', out, '-l', 'n', '-Z3', '-z9', '--no-tile-compression', '--no-feature-limit', '--no-tile-size-limit',
                '--detect-shared-borders', '--coalesce-densest-as-needed', '--simplification=4', '--force', '-q', geo], check=True)
