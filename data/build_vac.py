"""Build Neighbourly's Vacation mode: places to visit around the world, rated out of 10.

Inputs in RAW (from data/fetch_vac.py):
  wv.csv      Wikidata: every item with an English Wikivoyage guide, its country, coordinates and how many
              Wikipedia and sister-site editions cover it (CC0)
  text.json   Wikivoyage guide text for each guide, taken from the Wikivoyage database download (CC BY-SA 4.0)
              (dumps.wikimedia.org/enwikivoyage/latest/enwikivoyage-latest-pages-articles.xml.bz2)
and the area files the other builds made, for the safety score: uk/ew.geojson, ca/ca.geojson, us/us.geojson, au/au.geojson.

Rating (0-100, shown out of 10):
  50% fame: how many Wikipedia and sister-site language editions cover the place, on a log scale where the
      most-covered place listed scores 100
  30% things to see and do: sights and activities its guide lists (big cities include their district pages),
      on the same kind of scale
  20% safety: the Neighbourly safety score where the place is, where there is one: in England & Wales
      the middle score of its council area (a tourist centre has few residents, so its own score misleads),
      in Canada the municipality's, in the USA the city's
      (otherwise a neutral 50)

Outputs: data/vacation.json  [id, name, region, lng, lat, score, editions, sights, safety (-1 none), kind]
         data/vac/{id}.json  {intro, sights: [[name, text, see|do]], url}
Run: python3 data/build_vac.py RAW SCRATCH   (SCRATCH holds uk/, ca/, us/)
"""
import sys, os, re, csv, json, math, bisect, collections, html
from shapely.geometry import shape, Point
from shapely.strtree import STRtree

RAW, SCR = sys.argv[1], sys.argv[2]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = {'AL':'Alabama','AK':'Alaska','AZ':'Arizona','AR':'Arkansas','CA':'California','CO':'Colorado','CT':'Connecticut','DE':'Delaware','DC':'Washington, D.C.','FL':'Florida','GA':'Georgia','HI':'Hawaii','ID':'Idaho','IL':'Illinois','IN':'Indiana','IA':'Iowa','KS':'Kansas','KY':'Kentucky','LA':'Louisiana','ME':'Maine','MD':'Maryland','MA':'Massachusetts','MI':'Michigan','MN':'Minnesota','MS':'Mississippi','MO':'Missouri','MT':'Montana','NE':'Nebraska','NV':'Nevada','NH':'New Hampshire','NJ':'New Jersey','NM':'New Mexico','NY':'New York','NC':'North Carolina','ND':'North Dakota','OH':'Ohio','OK':'Oklahoma','OR':'Oregon','PA':'Pennsylvania','RI':'Rhode Island','SC':'South Carolina','SD':'South Dakota','TN':'Tennessee','TX':'Texas','UT':'Utah','VT':'Vermont','VA':'Virginia','WA':'Washington','WV':'West Virginia','WI':'Wisconsin','WY':'Wyoming'}
COUNTRY = {'Q145': 'UK', 'Q16': 'Canada', 'Q30': 'USA'}
SHORT = {"People's Republic of China": 'China', 'Kingdom of the Netherlands': 'Netherlands', 'Kingdom of Denmark': 'Denmark', 'Republic of Ireland': 'Ireland',
         'Federated States of Micronesia': 'Micronesia', 'The Bahamas': 'Bahamas', 'The Gambia': 'Gambia'}

# ---------- wikitext helpers ----------
def templates(s):
    """Top-level {{...}} templates in s, as (start, end, body)."""
    out, i = [], 0
    while True:
        a = s.find('{{', i)
        if a < 0: return out
        d, j = 0, a
        while j < len(s) - 1:
            if s.startswith('{{', j): d += 1; j += 2; continue
            if s.startswith('}}', j):
                d -= 1; j += 2
                if d == 0: break
                continue
            j += 1
        out.append((a, j, s[a + 2:j - 2])); i = j

def plain(s):
    s = re.sub(r'<ref[^>]*/>|<ref.*?</ref>', '', s, flags=re.S)
    s = re.sub(r'<!--.*?-->', '', s, flags=re.S)
    for a, b, _ in reversed(templates(s)): s = s[:a] + s[b:]
    s = re.sub(r'\[\[(?:File|Image):[^\]]*\]\]', '', s, flags=re.I)
    s = re.sub(r'\[\[(?:[^|\]]*\|)?([^\]]*)\]\]', r'\1', s)
    s = re.sub(r'\[https?://\S+ ([^\]]*)\]', r'\1', s)
    s = re.sub(r'\[https?://\S+\]', '', s)
    s = re.sub(r"'{2,}", '', s)
    s = re.sub(r'<[^>]+>', '', s)
    s = html.unescape(s)
    s = re.sub(r'\(\s*[,;:]?\s*\)', '', s)          # brackets left empty by removed pronunciation templates
    s = re.sub(r'\s+([,.;:])', r'\1', s)
    return re.sub(r'\s+', ' ', s).strip()

def sentences(s, n, limit):
    out = ''
    for x in re.split(r'(?<=[.!?])\s+(?=[A-Z0-9"“])', s):
        if out and (len(out) + len(x) > limit or out.count('. ') + 1 >= n): break
        out = (out + ' ' + x).strip()
    return out if len(out) <= limit + 40 else out[:limit].rsplit(' ', 1)[0] + '…'

def fields(body):
    parts, d, cur = [], 0, ''
    for ch in body:      # split on | at depth 0
        if ch in '{[': d += 1
        if ch in '}]': d -= 1
        if ch == '|' and d == 0: parts.append(cur); cur = ''
        else: cur += ch
    parts.append(cur)
    f = {}
    for p in parts[1:]:
        if '=' in p: k, v = p.split('=', 1); f[k.strip().lower()] = v.strip()
    return parts[0].strip().lower(), f

STATUS = re.compile(r'^\s*(outline|usable|guide|star)\s*(city|hugecity|huge city|park|ruralarea|rural area|district|region|airport|country|itinerary|topic|diveguide|dive guide|event|travel topic)\s*$', re.I)
KIND = {'city': 'city', 'hugecity': 'city', 'huge city': 'city', 'park': 'park', 'ruralarea': 'rural', 'rural area': 'rural'}

def parse(text, district=False):
    if not text or text.lstrip().lower().startswith('#redirect'): return None
    kind = status = part = None
    sights = []
    for a, b, body in templates(text):
        name, f = fields(body)
        m = STATUS.match(name)
        if m: status, kind = m.group(1).lower(), m.group(2).lower()
        if name == 'ispartof': part = body.split('|', 1)[1].strip() if '|' in body else None
        if name in ('disamb', 'disambiguation', 'surname', 'printdisamb'): return None
        if name in ('see', 'do') or (name in ('listing', 'marker') and f.get('type', '').lower() in ('see', 'do')):
            t = name if name in ('see', 'do') else f['type'].lower()
            n = plain(f.get('name', ''))
            if n: sights.append((n, sentences(plain(f.get('content', '')), 1, 140), t))
    if district: return {'sights': sights}
    if kind not in KIND: return None
    lead = text.split('\n==', 1)[0]
    lead = '\n'.join(l for l in lead.split('\n') if not l.lstrip().startswith((':', '*', '#', '|', '{|')))   # notes, lists, tables
    intro = sentences(plain(lead), 3, 420)
    return {'kind': KIND[kind], 'status': status, 'part': part, 'intro': intro, 'sights': sights}

# ---------- areas for safety and region names ----------
def areas(path):
    g, p = [], []
    for f in json.load(open(path))['features']:
        g.append(shape(f['geometry'])); p.append(f['properties'])
    return STRtree(g), g, p
UKLA = collections.defaultdict(list)
for f in json.load(open(f'{SCR}/uk/ew.geojson'))['features']:
    if f['properties']['s'] >= 0: UKLA[f['properties']['la']].append(f['properties']['s'])
UKLA = {k: sorted(v)[len(v) // 2] for k, v in UKLA.items()}
# Australia, like England & Wales, uses the council's median suburb (a city centre alone would look worse than the town)
AULA = collections.defaultdict(list)
for f in json.load(open(f'{SCR}/au/au.geojson'))['features']:
    if f['properties']['s'] >= 0: AULA[f['properties']['la']].append(f['properties']['s'])
AULA = {k: sorted(v)[len(v) // 2] for k, v in AULA.items()}
AREAS = {c: areas(f'{SCR}/{d}') for c, d in (('UK', 'uk/ew.geojson'), ('Canada', 'ca/ca.geojson'), ('USA', 'us/us.geojson'), ('Australia', 'au/au.geojson'))}
def area_at(country, lng, lat):
    tree, g, p = AREAS[country]; pt = Point(lng, lat)
    for i in tree.query(pt):
        if g[i].contains(pt): return p[i]
    return None

# ---------- build ----------
text = json.load(open(f'{RAW}/text.json'))
meta = json.load(open(f'{RAW}/meta.json'))   # title -> [status, part of]
def nation(part, n=0):
    # follow "part of" up to Scotland / Northern Ireland / Wales / England (Jersey, Guernsey and the Isle of Man stay as they are)
    if not part or n > 8: return ''
    if part in ('Scotland', 'Northern Ireland', 'Wales', 'England'): return '' if n == 0 else part
    return nation(meta.get(part, ['', ''])[1], n + 1)
# London's MSOAs, so places there say "London" rather than the borough
LONDON = {f['properties']['c'] for f in json.load(open(f'{SCR}/uk/ew.geojson'))['features'] if f['properties']['c'] < 'E02000984'}
# big cities keep their sights on district pages ("London/Westminster"): count those too, at any depth
dist = json.load(open(f'{RAW}/districts.json'))
def district_sights(t, seen=()):
    out = []
    for dt, body in dist.get(t, []):
        if dt in seen: continue
        out += parse(body, district=True)['sights'] + district_sights(dt, seen + (dt,))
    return out
views = {}
for r in csv.DictReader(open(f'{RAW}/wv.csv')): views[r['title']] = max(views.get(r['title'], 0), int(r['links']))
claims = collections.defaultdict(set)
for r in csv.DictReader(open(f'{RAW}/wv.csv')): claims[r['title']].add(r['country'])
seen, places = set(), []
for r in csv.DictReader(open(f'{RAW}/wv.csv')):
    t = r['title']
    if t in seen: continue
    seen.add(t)
    info = parse(text.get(t, ''))
    if not info or views.get(t, 0) < 3: continue
    info['sights'] += district_sights(t)
    qid = r['country'].rsplit('/', 1)[1]; country = COUNTRY.get(qid, SHORT.get(r['countryLabel'], r['countryLabel']))
    lat, lng = float(r['lat']), float(r['lon'])
    a = area_at(country, lng, lat) if country in AREAS else None
    if country == 'UK':
        if a: region = 'London, England' if a['c'] in LONDON else f"{a['la']}, {'Wales' if a['c'].startswith('W') else 'England'}"
        else: region = ', '.join(x for x in (info['part'], nation(info['part'])) if x) or 'UK'
    elif country == 'Canada':
        region = a['la'].rsplit(', ', 1)[-1] if a else (info['part'] or 'Canada')
    elif country == 'USA':
        st = (a.get('cty') or a.get('la') or '').rsplit(', ', 1)[-1] if a else ''
        region = STATE.get(st, info['part'] or 'USA')
    else:
        part = re.sub(r' \(.*\)$', '', (info['part'] or '').replace('_', ' ')).strip()
        part = part if part != country else ''
        # a place more than one country claims (Wikidata lists several) shows only its local region, taking no side
        region = part if len(claims[t]) > 1 and part else ', '.join(x for x in (part, country) if x)
    safety = a['s'] if a and a.get('s', -1) is not None and a.get('s', -1) >= 0 else -1
    if country == 'UK' and a: safety = UKLA.get(a['la'], -1)   # whole council area (England & Wales)
    if country == 'Australia' and a and not a['la'].startswith('Unincorporated'): safety = AULA.get(a['la'], -1)
    name = re.sub(r' \((.*)\)$', '', t)            # "Banff (Alberta)" -> "Banff"
    nsee = sum(1 for x in info['sights'])
    places.append(dict(t=t, name=name, region=region, lng=lng, lat=lat, views=views[t], n=nsee, s=safety, kind=info['kind'], info=info))
print('places', len(places), collections.Counter(p['kind'] for p in places))

# on a log scale against the most famous / busiest place, so London and New York stay apart from a market town
top_f = math.log(max(p['views'] for p in places)); top_n = math.log1p(max(p['n'] for p in places))
for p in places:
    i, th = 100 * math.log(p['views']) / top_f, 100 * math.log1p(p['n']) / top_n
    p['score'] = round(0.5 * i + 0.3 * th + 0.2 * (p['s'] if p['s'] >= 0 else 50), 1)

slug = lambda t: re.sub(r'[^A-Za-z0-9]+', '_', t).strip('_')
out = f'{ROOT}/data/vac'; os.makedirs(out, exist_ok=True)
for f in os.listdir(out): os.remove(f'{out}/{f}')
rows, ids = [], set()
for p in sorted(places, key=lambda p: -p['score']):
    pid = slug(p['t'])
    while pid in ids: pid += '_'
    ids.add(pid)
    rows.append([pid, p['name'], p['region'], round(p['lng'], 5), round(p['lat'], 5), p['score'], p['views'], p['n'], round(p['s'], 1), p['kind']])
    # best sights first: ones with a description, then the rest; at most 8
    sg = sorted(p['info']['sights'], key=lambda x: not x[1])[:8]
    json.dump({'intro': p['info']['intro'], 'sights': [list(x) for x in sg],
               'url': 'https://en.wikivoyage.org/wiki/' + p['t'].replace(' ', '_')},
              open(f'{out}/{pid}.json', 'w'), separators=(',', ':'), ensure_ascii=False)
json.dump(rows, open(f'{ROOT}/data/vacation.json', 'w'), separators=(',', ':'), ensure_ascii=False)
for nm in ('London', 'New York City', 'Chicago', 'Vancouver', 'Banff', 'Bath', 'Cardiff', 'San Francisco', 'Las Vegas'):
    r = next((r for r in rows if r[1] == nm), None); print('  check', r)
print('top 25:'); [print(' ', r[5], r[1], '|', r[2], '|', r[6], 'editions', r[7], 'sights', r[8]) for r in rows[:25]]
