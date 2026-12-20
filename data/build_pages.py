"""Build Neighbourly's search-engine pages: one small static page per town, suburb or vacation place,
plus index pages and sitemap.xml, so people searching "is Bondi a good place to live" can find the site.

Every number on a page comes from the same data as the map, scored the same way as the map's default
(60% safety, 40% housing, cheaper is better). Each page links to the live map for the full detail.

Inputs: SCR/uk/ew.geojson, SCR/ca/ca.geojson, SCR/us/us.geojson, SCR/au/au.geojson (from the build_* scripts),
data/vacation.json and data/vac/*.json.
Run: python3 data/build_pages.py SCR
"""
import sys, os, re, json, html, shutil, statistics, collections, unicodedata, datetime

SCR = sys.argv[1]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = 'https://ethanlynn9.github.io/neighbourly/'   # change here when the site moves to its own domain
OUT = f'{ROOT}/p'
TOP_VAC = 5000
TODAY = datetime.date.today().isoformat()
esc = lambda s: html.escape(str(s if s is not None else ''), quote=True)

def score(p):
    if p.get('s', -1) is None or p.get('s', -1) < 0: return None
    if p.get('h', -1) < 0: return round(p['s']) / 10
    return round((60 * p['s'] + 40 * p['h']) / 100) / 10
def band(s): return 'n' if s is None else 'g' if s >= 7 else 'y' if s >= 4 else 'r'
WORD = {'g': 'Great place to live', 'y': 'Okay, worth a closer look', 'r': 'Think twice', 'n': 'Not enough data yet'}
VWORD = lambda s: 'Must see' if s >= 75 else 'Well worth a visit' if s >= 60 else 'Worth a visit' if s >= 45 else 'Hidden gem'
def money(v, sym):
    return sym + (f'{v / 1e6:.2f}m' if v >= 1e6 else f'{round(v / 1000)}k')
def slug(*parts):
    s = unicodedata.normalize('NFKD', ' '.join(p for p in parts if p)).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')[:90] or 'place'
used = set()
def uniq(s):
    base, i = s, 2
    while s in used: s = f'{base}-{i}'; i += 1
    used.add(s); return s

CSS = """body{margin:0;font:16px/1.55 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#0b1020;color:#e3e9f5}
a{color:#7cc4ff}main{max-width:720px;margin:0 auto;padding:20px 18px 60px}header a{font-weight:800;font-size:22px;color:#fff;text-decoration:none}
header a span{color:#7cc4ff}.where{color:#9aa6bd;margin:22px 0 2px}h1{font-size:30px;line-height:1.15;margin:0 0 14px}
.score{display:flex;gap:14px;align-items:center;margin:6px 0 18px}.dial{width:74px;height:74px;border-radius:50%;display:grid;place-items:center;font-size:26px;font-weight:800;color:#0b1020}
.g{background:#2ecc71}.y{background:#f4c430}.r{background:#e8453c}.n{background:#8a8f98}.verdict{font-weight:700;font-size:19px}.verdict small{display:block;font-weight:400;font-size:14px;color:#9aa6bd}
h2{font-size:19px;margin:26px 0 6px}p{margin:6px 0}.warn{color:#f4c430}.btn{display:inline-block;background:#7cc4ff;color:#0b1020;font-weight:700;padding:12px 18px;border-radius:12px;text-decoration:none;margin:16px 0}
ul{padding-left:20px}li{margin:3px 0}.pill{display:inline-block;min-width:34px;text-align:center;border-radius:8px;padding:0 6px;font-weight:700;color:#0b1020;margin-right:6px}
footer{margin-top:40px;font-size:13px;color:#9aa6bd}"""

def page(path, title, desc, where, h1, dial, verdict, sub, body, cta, credits):
    url = SITE + 'p/' + path
    d = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title><meta name="description" content="{esc(desc)}"><link rel="canonical" href="{url}">
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{url}"><meta property="og:type" content="website">
<link rel="stylesheet" href="{'../' * path.count('/')}p.css"></head><body><main>
<header><a href="{'../' * path.count('/')}../">Neighbour<span>ly</span></a></header>
<p class="where">{esc(where)}</p><h1>{esc(h1)}</h1>
<div class="score"><div class="dial {dial[1]}">{dial[0]}</div><div class="verdict">{esc(verdict)}<small>{esc(sub)}</small></div></div>
{body}
<a class="btn" href="{cta}">Open on the live map</a>
<footer><p>{credits}</p><p>Scores are calculated from public data, not reviews, and are a starting point, not advice. Updated {TODAY}.
<a href="{'../' * path.count('/')}../terms.html">Terms</a> · <a href="{'../' * path.count('/')}../privacy.html">Privacy</a> · <a href="{'../' * path.count('/')}index.html">All places</a></p></footer>
</main></body></html>"""
    os.makedirs(os.path.dirname(f'{OUT}/{path}'), exist_ok=True)
    open(f'{OUT}/{path}', 'w').write(d)
    return url

def load(f): return [x['properties'] for x in json.load(open(f'{SCR}/{f}'))['features']]
def types(t): return ', '.join(f'{esc(k)} ({int(v):,})' for k, v in (x.split(':') for x in str(t or '').split('|') if ':' in x))
def trend(now, before):
    if not before: return ''
    d = round((now - before) / before * 100)
    return ' The count changed a lot from the year before, which usually means a change in how crimes were reported.' if abs(d) > 50 else f" {'Down' if d <= 0 else 'Up'} {abs(d)}% on the year before."
def dialv(s): return (f'{s:.1f}' if s is not None else '–', band(s))
def house_score(p): return None if p.get('h', -1) < 0 else p['h']
pages = collections.defaultdict(list)   # index section -> [(name, sub, path, score)]
sitemap = []
if os.path.isdir(OUT): shutil.rmtree(OUT)
os.makedirs(OUT); open(f'{OUT}/p.css', 'w').write(CSS)

UK_CREDIT = 'Crime: police.uk (Open Government Licence v3.0). House prices: HM Land Registry Price Paid Data (OGL v3.0, Crown copyright). Population and boundaries: Office for National Statistics (OGL v3.0).'
CA_CREDIT = 'Adapted from Statistics Canada (Crime Severity Index 2025; 2021 Census). This does not constitute an endorsement by Statistics Canada of this product.'
US_CREDIT = 'Crime: FBI Crime Data Explorer, Crime in the United States 2025. Population: US Census Bureau. Home values: Zillow Home Value Index (ZHVI), Zillow Research.'
AU_CREDIT = {'NSW': 'Crime: NSW Bureau of Crime Statistics and Research. Population and boundaries: Australian Bureau of Statistics (CC BY 4.0).',
             'SA': 'Crime: South Australia Police; house prices: SA Department for Housing and Urban Development, via data.sa.gov.au (CC BY 4.0). Population and boundaries: Australian Bureau of Statistics (CC BY 4.0).'}

# ---------- England & Wales: one page per council area ----------
la = collections.defaultdict(list)
for p in load('uk/ew.geojson'): la[p['la']].append(p)
for name, ps in sorted(la.items()):
    sc = [(score(p), p) for p in ps if score(p) is not None]
    if len(sc) < 3: continue
    med = round(statistics.median(s for s, _ in sc), 1)
    nation = 'Wales' if ps[0]['c'].startswith('W') else 'England'
    rates = [p['rate'] for p in ps if p.get('rate') is not None]; prices = [p['p'] for p in ps if p.get('p')]
    best = sorted(sc, key=lambda x: -x[0])[:5]; worst = sorted(sc, key=lambda x: x[0])[:5]
    li = lambda xs: '<ul>' + ''.join(f'<li><span class="pill {band(s)}">{s:.1f}</span><a href="../../#area={esc(p["c"])}">{esc(p["n"])}</a></li>' for s, p in xs) + '</ul>'
    body = f"""<p>{esc(name)} has {len(ps)} neighbourhoods on Neighbourly. The middle neighbourhood scores {med:.1f} out of 10, from safety and house prices.</p>
<h2>Safety</h2><p>A typical neighbourhood here had {statistics.median(rates):.0f} reported crimes per 1,000 residents in the last 12 months (police.uk).</p>
{f'<h2>House prices</h2><p>The typical neighbourhood median sale price is {money(statistics.median(prices), "£")} (HM Land Registry, last 12 months).</p>' if prices else ''}
<h2>Highest-scoring neighbourhoods</h2>{li(best)}<h2>Lowest-scoring neighbourhoods</h2>{li(worst)}"""
    path = f"uk/{uniq('uk-' + slug(name))}.html"
    sitemap.append(page(path, f'Is {name} a good place to live? Safety and house prices | Neighbourly',
        f'{name}, {nation}: neighbourhood scores out of 10 from police crime figures and house prices. Typical score {med:.1f}.',
        nation, f'Living in {name}', dialv(med), WORD[band(med)], 'typical neighbourhood, out of 10', body, f'../../#area={esc(best[0][1]["c"])}', UK_CREDIT))
    pages['England and Wales'].append((name, nation, path, med))

# ---------- Canada: one page per municipality with a safety score ----------
CA_SRC = {'exact': 'Police: {}.', 'regional': 'Police: {}, which covers this whole region.',
          'metro': "This town's own police figures aren't published separately, so this is the average for the {}.",
          'estimate': 'Estimate from the nearest rural police detachment ({}).'}
for p in load('ca/ca.geojson'):
    s = score(p)
    if s is None: continue
    prov = p['la'].split(', ')[-1]
    house = f"<h2>Home values</h2><p>Median home value {money(p['p'], 'C$')} (owner estimates, 2021 Census), against {money(p['lam'], 'C$')} for {esc(prov)}.</p>" if p.get('h', -1) >= 0 else '<h2>Home values</h2><p>Home values are only published for places with 5,000 or more residents, so the score uses safety only.</p>'
    chg = f" {'Down' if p['chg'] <= 0 else 'Up'} {abs(round(p['chg']))}% on 2024." if p.get('chg') is not None else ''
    body = f"""<h2>Safety</h2><p>Crime Severity Index {p['csi']:.0f} in 2025 (Canada overall: 75; lower is safer). Safer than {round(p['s'])}% of Canadian police areas.{chg}</p>
<p>{esc(CA_SRC[p['m']].format(p['svc']))}</p>{'<p class="warn">This is an estimate from a nearby detachment, not this place&#39;s own figures.</p>' if p['m'] == 'estimate' else ''}{house}"""
    path = f"ca/{uniq('ca-' + slug(p['n'], prov))}.html"
    sitemap.append(page(path, f"Is {p['n']}, {prov} a good place to live? Crime and home values | Neighbourly",
        f"{p['n']}, {prov} scores {s:.1f} out of 10 on Neighbourly, from its Crime Severity Index and home values.",
        p['la'], f"Living in {p['n']}", dialv(s), WORD[band(s)], 'out of 10, from safety and housing', body, f"../../#area={esc(p['c'])}", CA_CREDIT))
    pages['Canada'].append((p['n'], prov, path, s))

# ---------- USA: one page per city or town police area (ZIPs grouped) ----------
city = collections.defaultdict(list)
for p in load('us/us.geojson'):
    if p.get('s', -1) >= 0 and p.get('m') != 'sheriff' and p.get('city'): city[p['city']].append(p)
for name, ps in sorted(city.items()):
    p0 = ps[0]; sc = sorted(((score(p), p) for p in ps), key=lambda x: -x[0]); med = round(statistics.median(s for s, _ in sc), 1)
    short = re.sub(r',[^,]*County,', ',', name)   # "Washington, Washington County, PA" -> "Washington, PA"
    per = lambda n: n / p0['cpop'] * 1000
    vals = [p['p'] for p in ps if p.get('p')]
    body = f"""<h2>Safety</h2><p>{p0['rate']:.0f} reported crimes per 1,000 residents in 2025 ({per(p0['vio']):.1f} violent, {per(p0['pro']):.1f} property), for about {p0['cpop']:,} people. Safer than {round(p0['s'])}% of US police areas.{trend(p0['vio'] + p0['pro'], p0.get('pv'))}</p>
{f'<h2>Home values</h2><p>Typical home value across its ZIP codes: {money(statistics.median(vals), "$")} (Zillow, November 2026).</p>' if vals else ''}
<h2>ZIP codes</h2><ul>{''.join(f'<li><span class="pill {band(s)}">{s:.1f}</span><a href="../../#area={esc(p["c"])}">{esc(p["n"])}</a></li>' for s, p in sc[:12])}</ul>"""
    path = f"us/{uniq('us-' + slug(short))}.html"
    sitemap.append(page(path, f'Is {short} a good place to live? Crime rate and home values | Neighbourly',
        f'{short}: {p0["rate"]:.0f} crimes per 1,000 residents in 2025 and typical home values by ZIP code. Neighbourly score {med:.1f} out of 10.',
        p0.get('cty') or short, f'Living in {short}', dialv(med), WORD[band(med)], 'typical ZIP code, out of 10', body, f"../../#area={esc(sc[0][1]['c'])}", US_CREDIT))
    pages['USA'].append((short, '', path, med))

# ---------- Australia: one page per scored suburb ----------
AU_STATE = {'NSW': 'New South Wales', 'SA': 'South Australia'}
for p in load('au/au.geojson'):
    s = score(p)
    if s is None or p.get('m'): continue   # estimates for tiny places stay on the map only
    house = (f"<h2>House prices</h2><p>Median house sale price about {money(p['p'], 'A$')} from {p['ps']:,} sales in the last four quarters, against {money(p['lam'], 'A$')} for the council.</p>"
             if p.get('h', -1) >= 0 else '<h2>House prices</h2><p>Not in yet for this suburb, so the score uses safety only.</p>')
    body = f"""<p>About {p['pop']:,} people live here (ABS, 2021 Census).</p>
<h2>Safety</h2><p>{p['rate']:.0f} reported crimes against people and property per 1,000 residents in the 12 months to September 2026 ({p['cr']:,} in total). Safer than {round(p['s'])}% of suburbs in {AU_STATE[p['st']]}.{trend(p['cr'], p.get('pv'))}</p>
{f'<p>Most common: {types(p["t"])}.</p>' if p.get('t') else ''}{'<p class="warn">Busy centre: few people live here but many visit, so crime per resident looks higher than it feels for someone living nearby.</p>' if p.get('busy') else ''}{house}"""
    path = f"au/{uniq('au-' + slug(p['n'], p['st']))}.html"
    sitemap.append(page(path, f"Is {p['n']}, {p['st']} a good place to live? Crime and house prices | Neighbourly",
        f"{p['n']}, {AU_STATE[p['st']]}: {p['rate']:.0f} crimes per 1,000 residents in the last year. Neighbourly score {s:.1f} out of 10.",
        p['la'], f"Living in {p['n']}", dialv(s), WORD[band(s)], 'out of 10, from safety and housing', body, f"../../#area={esc(p['c'])}", AU_CREDIT[p['st']]))
    pages['Australia'].append((p['n'], p['la'], path, s))

# ---------- Vacation: the best-rated places worldwide ----------
VC = 'Travel guide text from <a href="{}">Wikivoyage</a>, CC BY-SA 4.0. Place data from Wikidata (CC0).'
for r in sorted(json.load(open(f'{ROOT}/data/vacation.json')), key=lambda r: -r[5])[:TOP_VAC]:
    pid, name, region, lng, lat, sc, ed, nsee, safe, kind = r
    try: g = json.load(open(f'{ROOT}/data/vac/{pid}.json'))
    except Exception: g = {}
    sights = [x for x in g.get('sights', []) if x and x[0]][:8]
    body = (f"<h2>Why go</h2><p>{esc(g['intro'])}</p>" if g.get('intro') else '') + f"""
<h2>How it rates</h2><p>Covered by {ed} editions of Wikipedia and its sister sites, with {nsee} sights and activities in its travel guide.
{f'Safety {round(safe)} / 100 from local police figures.' if safe >= 0 else 'No local police figures, so safety counts as average.'}</p>""" + (
        '<h2>Top things to see and do</h2><ul>' + ''.join(f'<li><b>{esc(x[0])}</b>{(" – " + esc(x[1])) if len(x) > 1 and x[1] else ""}</li>' for x in sights) + '</ul>' if sights else '')
    path = f"travel/{uniq('visit-' + slug(name, region.split(', ')[-1]))}.html"
    s10 = sc / 10
    sitemap.append(page(path, f'{name}: is it worth visiting? Rating {s10:.1f}/10 and top sights | Neighbourly',
        f'{name}, {region}: rated {s10:.1f} out of 10 from fame, things to do and safety, with its top sights.',
        region, f'Visiting {name}', (f'{s10:.1f}', band(s10)), VWORD(sc), 'out of 10, from fame, things to do and safety', body,
        f"../../#place={esc(pid)}", VC.format(esc(g.get('url', 'https://en.wikivoyage.org/')))))
    pages['Places to visit'].append((name, region, path, s10))

# ---------- index pages and sitemap ----------
def index_page(path, title, sections):
    def item(n, w, p, s):
        pill = f'<span class="pill {band(s)}">{s:.1f}</span>' if s is not None else ''
        return f'<li>{pill}<a href="{esc(p)}">{esc(n)}</a>{" · " + esc(w) if w else ""}</li>'
    body = ''.join(f'<h2>{esc(k)}</h2><ul>' + ''.join(item(*x) for x in v) + '</ul>' for k, v in sections)
    d = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} | Neighbourly</title><meta name="description" content="{esc(title)}: safety and house price scores out of 10, from public data."><link rel="canonical" href="{SITE}p/{path}">
<link rel="stylesheet" href="{'../' * path.count('/')}p.css"></head><body><main><header><a href="{'../' * path.count('/')}../">Neighbour<span>ly</span></a></header><h1>{esc(title)}</h1>{body}
<footer><p><a href="{'../' * path.count('/')}index.html">All places</a></p></footer></main></body></html>"""
    os.makedirs(os.path.dirname(f'{OUT}/{path}') or OUT, exist_ok=True); open(f'{OUT}/{path}', 'w').write(d)
    sitemap.append(f'{SITE}p/{path}')
dirs = {'England and Wales': 'uk', 'Canada': 'ca', 'USA': 'us', 'Australia': 'au', 'Places to visit': 'travel'}
for k, v in pages.items():
    v.sort(key=lambda x: x[0].lower())
    index_page(f'{dirs[k]}/index.html', 'Places to visit worldwide' if k == 'Places to visit' else f'Places to live in {k}',
               [(k, [(n, w, p.split('/', 1)[1], s) for n, w, p, s in v])])
index_page('index.html', 'Every place on Neighbourly', [(k, [(f'All {len(v):,} places', '', f'{dirs[k]}/index.html', None)]) for k, v in pages.items()])
# one sitemap per section (p/uk/..., p/travel/...) and an index, which new sites get read more reliably
groups = collections.defaultdict(list)
for u in sitemap:
    rest = u[len(SITE):]
    groups[rest.split('/')[1] if rest.startswith('p/') and rest.count('/') > 1 else 'main'].append(u)
groups['main'].insert(0, SITE)
os.makedirs(f'{ROOT}/sitemaps', exist_ok=True)
for f in os.listdir(f'{ROOT}/sitemaps'): os.remove(f'{ROOT}/sitemaps/{f}')
for g, us in groups.items():
    with open(f'{ROOT}/sitemaps/{g}.xml', 'w') as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
        for u in us: f.write(f'<url><loc>{esc(u)}</loc><lastmod>{TODAY}</lastmod></url>\n')
        f.write('</urlset>\n')
with open(f'{ROOT}/sitemap.xml', 'w') as f:
    f.write('<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
    for g in sorted(groups): f.write(f'<sitemap><loc>{SITE}sitemaps/{g}.xml</loc><lastmod>{TODAY}</lastmod></sitemap>\n')
    f.write('</sitemapindex>\n')
print({k: len(v) for k, v in pages.items()}, 'pages', len(sitemap))
