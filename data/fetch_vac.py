"""Download what data/build_vac.py needs into RAW.

  1. Wikidata (two queries): every item in the UK, Canada or USA with an English Wikivoyage guide,
     with its coordinates, and how many Wikipedia/sister-site editions cover it
  2. The Wikivoyage database download (about 130 MB), then pull out the guides we need, every page's
     status and "part of", and the district pages of big cities

Run: python3 data/fetch_vac.py RAW
"""
import sys, os, subprocess
RAW = sys.argv[1]; os.makedirs(RAW, exist_ok=True)
UA = 'open-data-build/1.0'
Q1 = '''SELECT ?item ?country ?title ?lat ?lon WHERE {
  VALUES ?country { wd:Q145 wd:Q16 wd:Q30 }
  ?item wdt:P17 ?country .
  ?article schema:about ?item ; schema:isPartOf <https://en.wikivoyage.org/> ; schema:name ?title .
  ?item p:P625/psv:P625 [ wikibase:geoLatitude ?lat ; wikibase:geoLongitude ?lon ] .
}'''
Q2 = '''SELECT ?item ?title ?links WHERE {
  VALUES ?country { wd:Q145 wd:Q16 wd:Q30 }
  ?item wdt:P17 ?country ; wikibase:sitelinks ?links .
  ?article schema:about ?item ; schema:isPartOf <https://en.wikivoyage.org/> ; schema:name ?title .
}'''
for q, out in ((Q1, 'wv.csv'), (Q2, 'links.csv')):
    subprocess.run(['curl', '-sf', '-G', 'https://query.wikidata.org/sparql', '--data-urlencode', 'query=' + q,
                    '-H', 'Accept: text/csv', '-A', UA, '-o', f'{RAW}/{out}'], check=True)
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
