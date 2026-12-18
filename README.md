# lax-slnc-transpo
Data supporting the Silver Lake Neighborhood Council, published via GitHub Pages and at https://aviary.herebox.org/slnc/.

Pages: `/` SLNC data (last 30 days of 311 in five chosen types, transit map image), `/311/` 311 data, `/transit/` transit and walking connections, `/sunset/` Sunset Blvd East: Bus 4 from Douglas St to Union Station with the five busiest crossing lines (`/streets/` is an unlisted lighter transit map). The shared top and bottom menu is `site/nav.js`.

- `scripts/fetch.py` pulls from data.lacity.org (dataset `2cy6-i7zn`) into `site/data/cases.json`; refreshed daily by `.github/workflows/pages.yml`.
- Optional secret `SOCRATA_APP_TOKEN` (repo Settings → Secrets → Actions). Never commit it.
- `scripts/build_transit.py` (needs `shapely`) rebuilds `site/transit/data/transit.json` from LA Metro and LADOT GTFS; run by hand.
- `scripts/build_streets.py` (needs `shapely`) rebuilds `site/streets/data/streets.json` from the Caltrans All Roads layer; run it after `build_transit.py`.
- `scripts/build_metro.py [--series NAME] N` writes the metro-style diagrams in `site/metro/`; see [Metro-style maps](#metro-style-maps).
- `scripts/build_sunset.py` (needs `shapely`) rebuilds `site/sunset/data/sunset.json` (GTFS + Caltrans streets); run by hand. Set `PINNED` in it to fix the list of crossing lines.

## Metro-style maps

`scripts/build_metro.py` draws a simplified, metro-style diagram of the B and D Lines and buses 2, 4, 10, 14, 92, 93 and 182, with the Silver Lake, Ivanhoe and Echo Park lakes, the LA River and the 101, 5 and 2 freeways. It is hand-laid on a grid (horizontal, vertical and 45-degree lines only) and is not to scale. The layout began as a draft in [Metro Map Maker](https://metromapmaker.com/); the script re-creates and extends that draft rather than reading a Metro Map Maker file, so later changes are made in the script.

- `python3 scripts/build_metro.py N` writes `site/metro/silver-lake-metro-N.svg` and `.png` (full map, legend included). The front page and `/transit/` show one of these.
- `python3 scripts/build_metro.py --series mobile-tall N` writes `silver-lake-metro-mobile-tall-N.*`, a tall phone crop with larger text, route badges where lines leave the frame and no legend. Each series is set by an entry in `PROFILES` in the script; add a profile with another descriptor to start a new series (`mobile` was a first, wider test).
- `python3 scripts/build_metro.py --series print N` writes `silver-lake-transit-N-DATE.svg` and a one-page US Letter landscape `.pdf` (color, vector text, 0.35in margins), where N is the main map version it is based on and DATE is set in `PROFILES["print"]` (it also appears in the footer): the full map with a larger legend and a footer in the lower-right corner. The PDF is made with Chromium's print-to-PDF and is linked from the front page and `/transit/`.
- Every version is kept: the script refuses to overwrite an existing file, so use the next number for each revision. The script always holds the latest layout; earlier layouts are in git history.

Images used in the map live in `scripts/assets/` and are embedded in each SVG: the Union Station LA logo (from cdn.unionstationla.com) and the Los Angeles Dodgers logo (from Wikimedia Commons), both trademarks of their owners, and a swan icon from SVG Repo in the Twemoji style (Twemoji is CC BY 4.0; credited on the front page and `/transit/`), with its colors brightened.

Current versions, for reference:

- Full map: [site/metro/silver-lake-metro-44.png](site/metro/silver-lake-metro-44.png) ([SVG](site/metro/silver-lake-metro-44.svg))
- Print (Letter, landscape): [site/metro/silver-lake-transit-44-2026-12-16.pdf](site/metro/silver-lake-transit-44-2026-12-16.pdf)
- Phone: [site/metro/silver-lake-metro-mobile-tall-1.png](site/metro/silver-lake-metro-mobile-tall-1.png) ([SVG](site/metro/silver-lake-metro-mobile-tall-1.svg))

Reference images: excerpts of LA Metro's system map around Hollywood, Silver Lake, Glendale and Downtown, used to check routes, stations and street names. They are shown on `/transit/` below the metro-style diagram, linked to LA Metro's maps and schedules at https://www.metro.net/riding/schedules/.

- [site/metro/la-metro-map-excerpt-1.png](site/metro/la-metro-map-excerpt-1.png): Hollywood to Eagle Rock and Downtown, with bus line numbers and main streets
- [site/metro/la-metro-map-excerpt-2.png](site/metro/la-metro-map-excerpt-2.png): a more detailed version of the same area, with more street names (Silver Lake, Atwater Village, Fletcher, Riverside, Rampart, Alvarado)

## To do

- Replace the approximate aerial tram (LA ART) on the Sunset Blvd map with its official alignment and station locations when a source is available (now traced from the published route description; see `build_sunset.py`).
