# City packs

A city pack is the data that differs between cities. The code never names a city, currency, transit line or landmark, so adding a city means adding a folder here, not changing code.

## What a pack holds

```
cities/<id>/
  city.json        required: city metadata, places, modes, datasets, rental notes
  sources.json     required: the source directory for this city (a list of source entries)
  README.md        how to build local data and start a search
  footprints.json  optional: GeoJSON outlines of buildings being considered
  surroundings.json optional: GeoJSON outlines of nearby buildings
  ground.json      optional: GeoJSON water, parks, piers and roads
```

`city.json` and `sources.json` must pass the contracts in [`contracts/`](../contracts). Validate a pack with:

```
python3 -m aptsearch validate cities/<id>
```

Pack ids are lowercase with dashes, and a source's `city_ids` must include the pack's `id`.

## Add a new city without changing code

1. Copy the shape of [`new-york-city/`](new-york-city/): `city.json`, `sources.json`, and a `README.md`.
2. Fill `city.json` with public facts: id, name, country, timezone, locale, currency, area unit, center, bounds, neighborhoods, landmarks, travel modes, disruptions, datasets and dated rental notes.
3. Fill `sources.json` from a documented source review. Each entry records the access method, whether permission is permitted, whether software may read it on a schedule, the documentation and terms links, and the review date. Set `automated: true` only when the publisher's terms allow scheduled reading and the access path is documented.
4. Validate with `python3 -m aptsearch validate cities/<id>` and add the pack to the offline tests:
   `python3 -B -m unittest discover -s cities/tests -t .`
5. Start a search with `python3 starter/start.py --new NAME --city <id> --most AMOUNT`.

Never put a real person's details, personal addresses, budgets, saved portal pages, photos, keys or private listings in a pack. Real data belongs in `workspace/`, which Git ignores.

## Local-only datasets

Some public data is too large to commit or its license does not allow republishing the raw files. Examples are building footprints, street graphs, GTFS timetables, bike-share trips and map tiles. These datasets are described in `city.json` with `path: null`, a license, an attribution, and a date.

The person builds them locally:

- Download the file from the publisher listed in `datasets[].url` or `sources.json`.
- Keep it out of Git, inside a workspace copy of the pack.
- Set `datasets[].path` to a path relative to the city folder. Paths are never absolute and never contain `..`.
- For a `timetable` dataset, set `valid_until` to the last service date in the feed. Do not extend a calendar by hand, and keep a still-valid schedule until the operator's changeover.

The New York City pack includes [`local_pack.py`](new-york-city/local_pack.py), which copies the pack into `workspace/cities/<id>/` and registers local files without downloading anything.

## Workspace override

`workspace/cities/<id>/` wins over `cities/<id>/`. The starter checks the workspace first, so a person can build local datasets, edit metadata or add a private pack without touching the shared repository. The search copies the city files when it begins, so later changes to a pack do not reach an existing search.

```
cities/new-york-city/          shared, public, committed
workspace/cities/new-york-city/ private override with local datasets, never committed
```

## Packs in this repository

| Id | City | Notes |
| --- | --- | --- |
| [`new-york-city`](new-york-city/) | New York City, US | Public metadata and source directory; local datasets built on this computer |
