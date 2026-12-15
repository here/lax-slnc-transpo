# lax-slnc-transpo
Data supporting the Silver Lake Neighborhood Council, published via GitHub Pages and at https://aviary.herebox.org/slnc/.

Pages: `/` SLNC data (last 30 days of 311 in five chosen types, transit map image), `/311/` 311 data, `/transit/` transit and walking connections, `/sunset/` Sunset Blvd East: Bus 4 from Douglas St to Union Station with the five busiest crossing lines (`/streets/` is an unlisted lighter transit map). The shared top and bottom menu is `site/nav.js`.

- `scripts/fetch.py` pulls from data.lacity.org (dataset `2cy6-i7zn`) into `site/data/cases.json`; refreshed daily by `.github/workflows/pages.yml`.
- Optional secret `SOCRATA_APP_TOKEN` (repo Settings → Secrets → Actions). Never commit it.
- `scripts/build_transit.py` (needs `shapely`) rebuilds `site/transit/data/transit.json` from LA Metro and LADOT GTFS; run by hand.
- `scripts/build_streets.py` (needs `shapely`) rebuilds `site/streets/data/streets.json` from the Caltrans All Roads layer; run it after `build_transit.py`.
- `scripts/build_metro.py N` writes `site/metro/silver-lake-metro-N.svg` and `.png`, a hand-laid metro-style diagram (B and D Lines, buses 2, 4, 10, 92, 93, 182, lakes, LA River, freeways) shown on the front page under Transit. Versions are kept: it refuses to overwrite an existing N, so bump N for each revision.
- `scripts/build_sunset.py` (needs `shapely`) rebuilds `site/sunset/data/sunset.json` (GTFS + Caltrans streets); run by hand. Set `PINNED` in it to fix the list of crossing lines.

## Data and evidence

The transit and Sunset maps show modeled service from published schedules. Aviary reports sampled bus speeds on selected corridors. The [November 25, 2026 evidence baseline](docs/PUBLICATION_BASELINE.md) documents the map dates, the historical 311 refresh and the limits of cross-corridor comparisons. The [evidence checklist](docs/EVIDENCE_CHECKLIST.md) tracks completed verification and open questions.

## To do

- Replace the approximate aerial tram (LA ART) on the Sunset Blvd map with its official alignment and station locations when a source is available (now traced from the published route description; see `build_sunset.py`).
