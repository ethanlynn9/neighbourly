# Neighbourly

A 3D globe for finding good places to live. Every neighbourhood is shaded red, yellow or green and scored out of 10 from official crime and house price data.

**Live now:** England and Wales (7,264 neighbourhoods), Canada (5,161 municipalities), USA (33,791 ZIP codes).
**Vacation mode:** about 25,600 places to visit worldwide, rated out of 10.
**Next:** user reviews, Scotland, the rest of Australia (Victoria, Queensland, WA, Tasmania, ACT, NT) and NSW house prices.

## How the score works

- **Safety:** crimes reported to police in the last 12 months per 1,000 residents, ranked against every neighbourhood in England and Wales (100 = safest).
- **Housing:** the neighbourhood's median sale price against its council area. "Cheaper is better" or "Pricier is better" is the viewer's choice.
- **Score** = safety and housing mixed by the viewer's slider (60/40 by default), out of 10. 7+ is green, 4–6.9 yellow, under 4 red. Grey means not enough data.

Known gaps are shown, never guessed:
- Greater Manchester Police publish no street-level data to police.uk, so those areas are grey.
- Nottinghamshire and South Wales missed one month each, so their totals are scaled to a full year.
- Neighbourhoods with fewer than 5 sales are scored on safety only.

## Data (Open Government Licence v3.0)

| What | Source | Period |
|---|---|---|
| Borders | ONS Middle Layer Super Output Areas 2021 | 2021 |
| Names | House of Commons Library MSOA names | latest |
| Crime | police.uk street-level crime | Nov 2025 – Oct 2026 |
| Prices | HM Land Registry Price Paid (standard sales) | Nov 2025 – Oct 2026 |
| Population | ONS mid-2025 MSOA estimates | mid-2025 |
| Postcode lookup | ONS postcode → MSOA best fit | latest |

Contains public sector information licensed under the Open Government Licence v3.0. Contains HM Land Registry data © Crown copyright and database right 2026. Contains OS data © Crown copyright and database right 2026. Contains Royal Mail data © Royal Mail copyright and database right 2026. Contains National Statistics data © Crown copyright and database right 2026.

Scores are general information, not advice on where to live or invest.

## Files

- `index.html`, `style.css`, `app.js`: the site. The globe is MapLibre GL JS (in `vendor/maplibre/`, BSD licence) with OpenFreeMap's free OpenStreetMap map, so there is no map bill and no API key.
- `data/pc/`, `data/names*.json`: our own search files (UK postcodes, US ZIPs and towns, Canadian municipalities), built by `data/build_search.py`. Search never leaves the site.
- `tiles/ew/`: vector tiles of the neighbourhoods with their scores
- `data/names.json`: neighbourhood names for search
- `tiles/ca/`, `tiles/us/`, `data/names_ca.json`, `data/names_us.json`: Canada and USA
- `data/`: scripts that rebuild everything: `fetch_uk.sh`, `postcodes_uk.py`, `crime_uk.py`, `build_uk.py`, `build_ca.py`, `build_us.py` (each script's header lists its sources)

## Canada and USA

- **Canada**, by municipality: safety is the 2025 Crime Severity Index of the police service for that place (Statistics Canada), ranked against every Canadian police area. Places without their own figures use their regional force, their metro area, or (shown as an estimate) the nearest rural detachment. Housing is the 2021 Census median owner-estimated value against the province; only published for places of 5,000+.
- **USA**, by ZIP: safety is 2025 crimes per 1,000 residents for the city, town or township police covering the ZIP (FBI Table 8), ranked against every reporting force. Outside towns with their own police, the county sheriff's figures are used (FBI Table 10, over the county's population outside those towns). Housing is the Zillow Home Value Index (Nov 2026) against the county's median ZIP.

Adapted from Statistics Canada; this does not constitute an endorsement by Statistics Canada of this product. FBI Crime Data Explorer. US Census Bureau. Zillow Home Value Index (ZHVI), Zillow Research. Australian Bureau of Statistics (CC BY 4.0). NSW Bureau of Crime Statistics and Research. South Australia Police and SA Department for Housing and Urban Development, data.sa.gov.au (CC BY 4.0).

## Vacation mode

Every place in the world with an English Wikivoyage travel guide (cities, towns, parks and countryside), rated out of 10:
50% how famous it is (how many language editions of Wikipedia and its sister sites cover it, on a log scale against the most-covered place), 30% things to see and do (sights and activities its guide lists, including a big city's district pages), 20% the Neighbourly safety score (neutral where there are no police figures). Each place shows a short guide, its top sights, a "Book a stay" link and a link to the full guide.

Built by `data/build_vac.py` from Wikidata (CC0) and the Wikivoyage database download (CC BY-SA 4.0). To earn from bookings, put your Booking.com affiliate ID in `PARTNER.booking` at the top of the Vacation section of `app.js`.

## Australia (data/build_au.py)

New South Wales and South Australia, by ABS suburb (SAL 2021). Safety: crimes against people and property per 1,000 residents
(2021 Census) in the latest 12 months, ranked within the state. NSW: BOCSAR SuburbData.zip (bocsarblob.blob.core.windows.net);
SA: SA Police crime statistics CSVs (data.sa.gov.au). Housing, SA only: Valuer-General quarterly median house sales, last four quarters,
against the council median. Places under 100 residents get an estimate: the median rate of the council's places with
100–2,000 residents (or the whole council where there are fewer than 3), marked `m` = small / council. Run: `python3 data/build_au.py RAW`.
Not yet: Victoria (crimestatistics.vic.gov.au refuses automated downloads), Queensland (police site has a bot check; the open data copy on data.qld.gov.au stops at Feb 2022, too old to use),
WA, Tasmania, ACT, NT; NSW house prices (the Valuer General site has a bot check).

## Pages for search engines (data/build_pages.py)

One static page per England & Wales council area, Canadian municipality, US city police area, Australian suburb, and the
top 5,000 vacation places, in `p/`, plus `sitemap.xml`. Same data and default scoring as the map. Rebuild after any data build:
`python3 data/build_pages.py SCRATCH`. Change `SITE` in the script if the site moves to its own domain.
