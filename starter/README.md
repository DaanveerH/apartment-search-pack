# Starter

Opens the apartment search in your browser with an invented city, so you can try all of it before setting anything up.

You need Python 3.11 or newer. There is nothing to install, no account and no key, and it works without a network connection.

## Try it

| On | Do this |
| --- | --- |
| Mac | Double-click `starter/Start.command` |
| Windows | Double-click `starter/Start.bat` |
| Any terminal | `python3 starter/start.py` |

Your browser opens a stylized, invented sample of Williamsburg, Brooklyn and the Domino Sugar Refinery on the East River, with the Lower East Side across the water and eleven invented homes. Every apartment, rent, price change and contact here is made up (`synthetic: true`). Stop with Ctrl+C or by closing the terminal window.

Things to try:

1. **Open Southside Mews 2.** On a normal day Sam's trip is fast enough. If one connection is missed it is not, so the home is ruled out.
2. **Change a limit.** Under Preferences, raise Sam's bad-day limit to 45 minutes and save. Southside Mews comes back.
3. **Look at an open question.** Berry Court 3F never says whether pets are allowed, and two sources quote different rents. Both show as things to check, never as a yes or a no.
4. **Mark a home.** Marked buildings stand out on the 3D map. The map says how much the others are lowered.
5. **Draft a message.** Turn drafts on under Preferences. The draft asks about whatever nobody has said. You copy it and send it yourself; the app has no way to send.

The 3D map shows the East River, Domino Park and its piers, the Domino Sugar Refinery's brick shell and smokestack with its stepped glass vault, the Williamsburg Bridge towers, deck and cables, and Williamsburg's rotated street grid across to the Lower East Side.

**Setup > Reset the sample** puts everything back.

## Set up your own search

`python3 starter/start.py --check` lists what is ready and what is missing. It changes nothing.

### 1. Describe your city

For [New York City](../cities/new-york-city/), skip to step 2 and use `--city new-york-city`.

For another city, create `workspace/cities/CITY-ID/city.json`. This is the smallest file that works. Replace every value with your city's.

```json
{
  "schema_version": "1.0", "id": "my-city", "name": "My City", "synthetic": false,
  "country": "US", "timezone": "America/Chicago", "locale": "en-US", "currency": "USD", "area_unit": "sqft",
  "center": {"lat": 40.0, "lng": -90.0},
  "bounds": {"south": 39.9, "west": -90.1, "north": 40.1, "east": -89.9},
  "neighborhoods": [{"id": "old-town", "name": "Old Town", "location": {"lat": 40.01, "lng": -90.01}}],
  "landmarks": [], "travel_modes": ["walk", "bike", "bus"], "disruptions": [], "datasets": [], "rental_notes": []
}
```

Three optional files beside it feed the 3D map. All are GeoJSON `FeatureCollection`s.

| File | Holds |
| --- | --- |
| `footprints.json` | Outlines of the buildings you are considering, with `building_id`, `height_m`, `height_basis` and `source` |
| `surroundings.json` | Outlines of other buildings, with `height_m` |
| `ground.json` | Water, parks, piers and roads, each with a `kind` |

Many cities publish building outlines as open data. Check the license and credit it under `datasets`. A home without an outline is a pin on the map, and a home without a location is only in the list.

### 2. Begin the search

```
python3 starter/start.py --new spring-move --city my-city --most 3000
```

`--most` is the most you would pay a month. Homes above it stay in the list and are marked. Add `--rule-out-over-limit` to leave them out instead, or change your mind later under Preferences. The Preferences page opens for the rest. Come back later with `python3 starter/start.py --search spring-move`.

The city files are copied into the search when it begins. Later changes to the city pack do not reach it.

Lease length and size only move the score. To rule homes out by either, give a number under Preferences and mark it firm. Homes whose lease or size is missing, over a week old, unclear or disputed then stay under "to check", with the reason.

If you find out yourself, open the home and use **Lease length and size**. Your answer decides for that home only, is marked as yours, and what each source said stays in view. It becomes a question again when a source says something new that differs, and for a lease when the rent changes or after 30 days. **Remove my answer** takes it back.

### 3. Add homes

Open **Add homes** at the bottom of the list. Type one in, or read a `.csv` or `.json` file you exported yourself, with one home to a row. A preview shows what will be added and how each column is read before anything is saved. Common column names such as `address`, `unit`, `rent`, `beds` and `available` are recognized. Leave blank what the listing does not say. A range or an estimate, such as `12 to 18 months` or `about 650`, is kept in those words and treated as a question.

No listing site is read automatically. `docs/sources/` records what each source allows.

### 4. Add trips

**Nothing in this project works out routes from street maps or timetables yet.** Look a trip up wherever you already do, then enter it under **Trips** on a home's page. Until then it says "not measured", and a home with a firm commute limit stays under "to check".

For several at once, use a `.csv` file with one way of making one trip to a row:

```csv
building,destination,legs,waits,slowest,slowest basis,evidence,looked up on
1 Pier Street,Clinic,walk 4 > ferry Harbor Line 14 > walk 3,5,41,missed connection,scheduled,2030-01-08
1 Pier Street,Clinic,bikeshare 24,,,,estimated,2030-01-08
```

| Column | Holds |
| --- | --- |
| `building` | The address, the building's name or its id. A home must already be in the search. |
| `destination` | The place as you named it under Preferences |
| `legs` | Each part in order, with the minutes last. The usual total is these plus `waits`. |
| `slowest` | Door to door on a bad day. Leave it empty if you do not know. |
| `slowest basis` | `observed range`, `missed connection`, `frequency` or `assumed buffer`; needed with `slowest` |
| `evidence` | `estimated` (the default), `scheduled` or `measured` |

Looking the same way up again replaces the earlier entry. Trips to a place you move or remove under Preferences are set aside, and return if you put it back.

### 5. Do it from the terminal

```
python3 starter/start.py --search spring-move --add-homes homes.csv --exported-at 2030-01-08 --column "Asking=rent.gross"
python3 starter/start.py --search spring-move --add-trips trips.csv
python3 starter/start.py --search spring-move --summary
python3 -m aptsearch validate workspace/searches/spring-move
```

`--summary` prints counts only, with no names, places or prices. It also counts homes known only from files you saved. Those results are provisional, because nothing has checked the homes since. Each run ends without opening the page. Stop the app first if it is open on the same search.

## Your data

- Everything you enter stays in `workspace/`, which Git ignores: `sample-search/` for the sample, `searches/NAME/` for yours. `--workspace FOLDER` or `APTSEARCH_WORKSPACE` moves it.
- The app listens on `127.0.0.1` only and refuses requests from other sites. The page's security policy blocks it from loading or sending anything elsewhere. Listing links open a website only when you click them.
- Your income is never asked for. A draft never includes your budget, workplace, trips or notes.
- Anyone who can use your computer account can read these files. They are not encrypted.

## What works and what does not yet

| Part | State |
| --- | --- |
| Sample city, preferences, ranking, marks, notes | Works |
| Trip comparison with usual and slowest times against your limits | Works on trips you type in or read from a file. No route calculation yet |
| Where each fact came from, and how old it is | Works |
| Settling a lease length or size yourself | Works. Other facts cannot be settled this way yet |
| Typed-in homes and CSV or JSON files | Works |
| Drafts, follow-up dates | Works. Sending is always up to you |
| 3D map | Works from local outlines. Falls back to a flat map without WebGL 2, and the list never depends on it |
| Automatic listing checks | The starter does not run [source adapters](../adapters/). Enter listings or import a file. |
| Real city packs, map tiles | New York City metadata and a source directory are included. Map tiles are separate. |
| Learning your taste, planning tours | Not included |
| E-bikes | Not a separate choice on the form yet (the data format has no `ebike` mode; core has a bike-plus-assumption workaround that the starter form filters out) |

Tested on macOS with Python 3.12 and 3.15 and Chrome. `Start.bat`, Linux, Safari and Firefox are untested.

If a port is taken, the app tries 4750 to 4759. Use `--port` for another. If the sample's files are damaged, `--fresh` restores them.

## For developers

| Path | Holds |
| --- | --- |
| `start.py` | The command line |
| `starter_app/bridge.py` | The only file that calls `core/` or knows where the map module is. A missing part is reported on the page |
| `starter_app/search.py` | One search on disk, and every change to it |
| `starter_app/server.py` | The local API from `docs/architecture.md` |
| `starter_app/checks.py` | The setup report |
| `web/` | The page: plain JavaScript modules, no build step |
| `sample/build.py` | Makes every sample file, pinning the sample clock in `sample/sample.json` (`2027-01-05`). Edit it, run it, commit the result, and restart with `--fresh` (or a temp `--workspace`) so an existing `sample-search` picks up changes |

The API adds five things to the documented one: `/api/state` also carries what the page needs to explain itself (`interview`, `decisions`, `changes`, `due`, `can`), changes reply with the new state, `/api/scene` accepts `theme`, `/api/shapes` returns local outlines, and `/api/sample/reset` restores the sample.

```
python3 -m unittest discover -s starter/tests
python3 starter/sample/build.py --check
node starter/tests/browser.mjs            # optional
```

The browser check needs Node, Chrome and an existing `playwright-core`. Without `axe-core` it still passes, but skips the accessibility scans and says so. This project includes neither package: `PLAYWRIGHT_CORE` and `AXE_CORE` can point at folders you already have. It fails on any request to another host, and `--shots FOLDER` saves screenshots.

The typeface is Instrument Sans, under the [SIL Open Font License](web/fonts/OFL.txt).
