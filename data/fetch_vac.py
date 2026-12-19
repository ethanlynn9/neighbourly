"""Download what data/build_vac.py needs into RAW.

  1. Wikidata, one query per country: every item with an English Wikivoyage guide, its country,
     coordinates and how many Wikipedia/sister-site editions cover it
  2. The Wikivoyage database download (about 130 MB), then pull out the guides we need, every page's
     status and "part of", and the district pages of big cities

Run: python3 data/fetch_vac.py RAW [--no-query] [--no-download]
"""
import sys, os, subprocess, csv, io, time
RAW = sys.argv[1]; os.makedirs(RAW, exist_ok=True)
UA = 'open-data-build/1.0'
def sparql(q):
    for attempt in range(4):
        p = subprocess.run(['curl', '-s', '-G', 'https://query.wikidata.org/sparql', '--data-urlencode', 'query=' + q,
                            '-H', 'Accept: text/csv', '-A', UA, '-w', '\n%{http_code}'], capture_output=True, text=True)
        body, code = p.stdout.rsplit('\n', 1)
        if code == '200': return list(csv.DictReader(io.StringIO(body)))
        time.sleep(10 * (attempt + 1))
    raise SystemExit('Wikidata query failed')
# every country (sovereign states, countries, dependencies), then one query per country: the whole world at once times out
COUNTRIES = sparql('''SELECT DISTINCT ?c ?cLabel WHERE { { ?c wdt:P31 wd:Q3624078 } UNION { ?c wdt:P31 wd:Q6256 } UNION { ?c wdt:P31 wd:Q46395 } UNION { ?c wdt:P31 wd:Q161243 }
  FILTER NOT EXISTS { ?c wdt:P576 [] } ?c rdfs:label ?cLabel FILTER(LANG(?cLabel)="en") }''')
Q = '''SELECT ?item ?title ?lat ?lon ?links WHERE {
  ?item wdt:P17 wd:%s ; wikibase:sitelinks ?links ; p:P625/psv:P625 [ wikibase:geoLatitude ?lat ; wikibase:geoLongitude ?lon ] .
  ?article schema:about ?item ; schema:isPartOf <https://en.wikivoyage.org/> ; schema:name ?title . }'''
if '--no-query' not in sys.argv:
    w = csv.writer(open(f'{RAW}/wv.csv', 'w', newline='')); w.writerow(['item', 'country', 'countryLabel', 'title', 'lat', 'lon', 'links'])
    for c in COUNTRIES:
        for x in sparql(Q % c['c'].rsplit('/', 1)[1]):
            w.writerow([x['item'], c['c'], c['cLabel'], x['title'], x['lat'], x['lon'], x['links']])
        time.sleep(0.5)
if '--no-download' not in sys.argv:
    subprocess.run(['curl', '-sf', '-A', UA, '-o', f'{RAW}/dump.xml.bz2',
                    'https://dumps.wikimedia.org/enwikivoyage/latest/enwikivoyage-latest-pages-articles.xml.bz2'], check=True)

import bz2, csv, json, re, xml.etree.ElementTree as ET
want = {r['title'] for r in csv.DictReader(open(f'{RAW}/wv.csv'))}
STATUS = re.compile(r'\{\{\s*((?:outline|usable|guide|star)\s*[a-z ]+?)\s*\}\}', re.I)
PART = re.compile(r'\{\{\s*IsPartOf\s*\|\s*([^}|]+)', re.I)
def pages():
    for ev, el in ET.iterparse(bz2.open(f'{RAW}/dump.xml.bz2'), events=('end',)):
        if el.tag.rsplit('}', 1)[-1] != 'page': continue
        if el.find('.//{*}ns').text == '0':
            r = el.find('.//{*}redirect')
            yield el.find('.//{*}title').text, (r.get('title') if r is not None else None), el.find('.//{*}text').text or ''
        el.clear()
text, red, meta = {}, {}, {}
for t, r, body in pages():                       # pass 1: wanted guides, redirects, status and parent of every page
    if r: red[t] = r; continue
    if t in want: text[t] = body
    st, pt = STATUS.search(body), PART.search(body)
    meta[t] = [st.group(1).lower() if st else '', pt.group(1).strip().replace('_', ' ') if pt else '']
for t in want:
    if t not in text and red.get(t) in text: text[t] = text[red[t]]
city = lambda s: s.endswith('city')
keep = {t for t, (s, p) in meta.items() if s.endswith('district') or (city(s) and p in meta and city(meta[p][0]))}
kids = {}
for t, r, body in pages():                       # pass 2: districts, and cities inside cities (Brooklyn)
    if not r and t in keep: kids.setdefault(meta[t][1], []).append([t, body])
for name, obj in (('text', text), ('meta', meta), ('districts', kids)): json.dump(obj, open(f'{RAW}/{name}.json', 'w'))
print('guides', len(text), 'of', len(want), '| big-city child pages', sum(map(len, kids.values())))
