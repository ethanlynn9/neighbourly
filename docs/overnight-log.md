# Overnight work log

## Session 1 (19 Dec, 06:30 UTC)
Done
- Tap to zoom: when the globe is zoomed out, tapping or clicking anywhere on the earth flies down to that spot.
- "About this area" in the neighbourhood panel: how many people live there (England and Wales), the nearest town's travel guide intro (from Wikivoyage), and the four best places to visit within 40 km, each tappable to open it in Vacation mode.

Needs you
- Nothing new. Still open: Tripadvisor feed application, Stay22 application, deleting the old Mapbox key if not done.

- USA filled in: ZIPs outside towns with their own police now use the county sheriff's FBI figures (Table 10), divided by the county's population outside those towns (Census 2024 estimates). ZIPs with a safety score went from 7,946 to 27,104 of 33,791.
- Big year-on-year swings (over 50%) now show a "treat with care" note instead of a percentage, since they usually mean a change in how police reported.

Not possible from allowed sources yet
- Canada: home values exist only for places of 5,000+ (2021 Census). England & Wales: Greater Manchester Police publish no street-level crime.

## Session 2 (19 Dec, 09:30 UTC)
Done
- Vacation mode is now worldwide: 25,627 places in every country with an English Wikivoyage guide, rated the same way (safety counts as average where Neighbourly has no police data). Top of the world list: Budapest, Moscow, Berlin, Paris, Beijing, Toronto, Rome.
- Places claimed by more than one country show only their local region, so the site takes no side.
- Cleaner guide text (no empty brackets left by pronunciation notes).

Needs you
- Nothing new.

Next
- Australia neighbourhoods (needs the Australian Bureau of Statistics and state police data hosts allowed: ask in the morning).
- Partner-link slots and docs/money-plan.md; docs/legal-checklist.md.

## Session 3 (19 Dec, 12:30 UTC)
Done
- Partner links ready: "Book a stay" (Booking.com, or Stay22 once its ID is set) and a new "Find tours and things to do" button (GetYourGuide). IDs go in `PARTNER` near the top of the Vacation section of `app.js`.
- Terms and privacy updated for both kinds of partner link.
- docs/money-plan.md: every way to earn, with realistic numbers (travel affiliates are small at first; moving and mortgage leads and a premium tier are the big ones).
- docs/legal-checklist.md: what is done on the site and what only you can do (contact email, who runs it, age, partner terms, Zillow terms, taxes, when to get a lawyer).
- Shareable links: every neighbourhood and place now has its own address (for example .../neighbourly/#place=Kyoto) and a Share button (the phone's share sheet, or copy the link).

Needs you
- Read docs/legal-checklist.md, the "You" section.

## Session 4 (19 Dec, 15:30 UTC)
- **Compare two areas:** open an area, tap "Compare", then tap or search another. A side-by-side table shows score, safety, housing and typical price.
- **Welcome card:** first-time visitors get four quick tips. It is shown once only (remembered on the device) and never when someone opens a shared link.
- **Needs you:** approve the Australia data hosts, apply to the partner programmes (Stay22, GetYourGuide, Travelpayouts) and send the IDs, and read the "You" list in docs/legal-checklist.md.

## 20 Dec, afternoon (while you were on a break)
- **Australian tiny places filled in:** about 2,600 localities with fewer than 100 residents now have a safety estimate, the typical rate of the small towns nearby (checked: it matches real small towns, 29 vs 28 per 1,000 in NSW and 24 vs 24 in SA). The panel says clearly when a score is an estimate.
- **Queensland:** police site has a bot check (left alone). The copy on data.qld.gov.au stops in Feb 2022, too old to use.
- **Needs you:** to add Victoria, approve discover.data.vic.gov.au (the Victorian government's open data site) when Claude asks.
