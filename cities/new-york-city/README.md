# New York City city pack

Public metadata and a source directory for the five boroughs of New York City. The pack contains no listings, no personal data and no downloaded datasets.

## Use it

From the repository root, after validating the pack:

```
python3 -m aptsearch validate cities/new-york-city
python3 starter/start.py --new my-search --city new-york-city --most 3000
python3 starter/start.py --search my-search
```

The city files are copied into the search when it begins. Nothing is fetched from the network.

## What is here

- `city.json` — New York City metadata, the five boroughs as area choices, public landmarks, travel modes, dataset entries with licenses and attribution, and dated rental notes linking their sources.
- `sources.json` — the documented source directory. Listing portals such as StreetEasy, Zillow, Apartments.com, Realtor.com, Listings Project and Craigslist are `link_only` and never automated. RentCast and REBNY need a plan or license. NYC Open Data, MTA feeds, Open NY, NYC Ferry, Citi Bike GBFS, HUD Fair Market Rents and OpenStreetMap are marked as automated where the terms allow it; everything else stays off until its condition is met.
- `local_pack.py` — offline helper that creates a workspace override and registers local dataset files.
- `../tests/test_city_packs.py` — offline checks for every pack under `cities/`.

The source review date for every entry is 2026-12-31 UTC, matching `docs/sources/new-york-city/`. Recheck the linked terms and dates before relying on them.

## Build local datasets

Large or non-republishable datasets are not committed. Download them from the publisher, put the files in `workspace/cities/new-york-city/`, then register them:

```
mkdir -p workspace/cities/new-york-city
python3 cities/new-york-city/local_pack.py --list
python3 cities/new-york-city/local_pack.py --out workspace/cities/new-york-city \
  --dataset building-footprints=footprints.geojson \
  --dataset street-graph-osm=ny-new-york.osm.pbf \
  --dataset mta-subway-timetable=gtfs_subway.zip \
  --valid-until mta-subway-timetable=2027-03-31
```

The script copies `city.json` and `sources.json` into the workspace folder, checks that each file is inside it, validates the result against the `city` contract and never downloads anything.

| Dataset id | Kind | Where to get it | Notes |
| --- | --- | --- | --- |
| `building-footprints` | building_footprints | [NYC Building Footprints](https://data.cityofnewyork.us/d/5zhs-2jue) | NYC Open Data terms; credit the City of New York |
| `street-graph-osm` | street_graph | [Geofabrik New York extract](https://download.geofabrik.de/north-america/us/new-york/index.html) | ODbL; credit © OpenStreetMap contributors |
| `mta-subway-timetable`, `mta-bus-timetable`, `mta-rail-timetable` | timetable | [MTA developers](https://www.mta.info/developers) | MTA feed terms; preserve feeds unchanged, use one applicable schedule per trip |
| `nyc-ferry-timetable` | timetable | [NYC Ferry developer tools](https://www.ferry.nyc/developer-tools/) | Revocable developer grant; do not republish raw feeds |
| `citibike-trips` | bikeshare_trips | [Citi Bike system data](https://citibikenyc.com/system-data) | Citi Bike data license restricts mining, extraction and standalone redistribution |
| `pluto`, HPD, DOB, NYC311, Housing Connect, bike routes, stormwater | other | [NYC Open Data](https://www.nyc.gov/opendata/get-started/FAQs) | NYC Open Data terms; exclude contact details, narrative text and unit-level identifiers |

For a timetable, set `valid_until` to the last service date in the feed's `calendar.txt` or `calendar_dates.txt`. A replacement file can arrive before its service starts: keep the still-valid schedule until the changeover and never extend a calendar by hand. Set `as_of` to the date you retrieved the data.

Because the shipped pack keeps `path: null` for every dataset, `python3 starter/start.py --check` still reports that street and timetable data are missing until the workspace override registers real files. Listing discovery is also manual: no source adapter runs yet.

## Licenses and attribution

- NYC Open Data: [city terms](https://www.nyc.gov/main/terms-of-use); credit the agency named in `city.json`.
- OpenStreetMap: [ODbL](https://www.openstreetmap.org/copyright); attribution and possible share-alike obligations for derivative databases.
- MTA: [developer terms](https://www.mta.info/developers/terms-and-conditions); host data off MTA servers if serving others, and review separate licensing before distributing an app or using maps, symbols or branding.
- NYC Ferry: [site terms](https://www.ferry.nyc/legal/) alongside the developer grant.
- Citi Bike: [data license](https://citibikenyc.com/data-sharing-policy); check before publishing any derived product.
- HUD Fair Market Rents: public schedules; the [API terms](https://www.huduser.gov/portal/dataset/api-terms-of-service.html) apply to API use.

This pack gives general information, not legal advice. Agency guidance and terms can change.
