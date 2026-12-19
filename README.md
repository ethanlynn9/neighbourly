# Neighbourly

A 3D globe for finding good places to live. Every neighbourhood is shaded red, yellow or green and scored out of 10 from official crime and house price data.

**Live now:** England and Wales, 7,264 neighbourhoods.
**Next:** Vacation mode, Scotland, Canada, Australia, USA.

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

- `index.html`, `style.css`, `app.js`: the site (Mapbox GL JS globe)
- `config.js`: Mapbox public token. Restrict it to the site's URL in Mapbox → Access tokens.
- `tiles/ew/`: vector tiles of the neighbourhoods with their scores
- `data/names.json`: neighbourhood names for search
- `data/`: scripts that rebuild everything: `fetch_uk.sh`, `postcodes_uk.py`, `crime_uk.py`, `build_uk.py`
