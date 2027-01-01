# Architecture

A household describes what it needs, listings come in from sources it is allowed to read, and the system turns both into a short list of homes to check, with a commute for each person and a map. It runs on one computer. Nothing is sent to anyone.

## How data moves

```
 sources --> adapters --> source-record --+
 exports, alerts, typed-in facts ---------+--> merge --> listing --+
                                                                   +--> shortlist --> map-scene --> 3D map
 interview --> preferences ----------------------------------------+        |
 city pack, timetables, street graph --> commute ------------------+        +--> draft --> the person sends it
```

Each name after an arrow is a contract in [`contracts/`](../contracts). Parts meet only at contracts, so any one of them can be replaced or tested alone.

## Principles

1. **Every fact names its source.** A listing keeps what each source said, and `field_sources` says which observation is shown. A value without a source is invalid.
2. **Unknown is an answer.** Null means nobody said. It is never treated as yes or no, and it becomes a question to ask.
3. **Permission first.** A source runs by itself only when its access is documented, its terms were read, and the date of that review is recorded. An address that merely backs a web page is not a documented API.
4. **Stop when refused.** On HTTP 401, 403 or 429, record it, back off and tell the person. Never try another way in.
5. **Fetch areas, match locally.** Ask outside services for a whole neighborhood and filter on this computer. A shortlist, home address or workplace leaves the computer only when the person approves that specific disclosure.
6. **The person sends messages.** Drafts are off until turned on. No contract has a state meaning "the system sent it".
7. **Cities are data.** Code never names a city, currency, transit line or landmark.
8. **Offline first.** Every part has tests that need no network, and the sample cities are invented.

## Runtime

- Python 3.11 or newer with the standard library only, and plain JavaScript modules in the browser. No build step.
- The app listens on `127.0.0.1` only, and refuses requests whose `Host` or `Origin` is not local.
- Run everything from the repository root. The contracts are read from the checkout, so installing the package elsewhere is not supported.

## Files

| Path | Holds | In Git |
| --- | --- | --- |
| `contracts/` | JSON Schemas | Yes |
| `aptsearch/` | Contract checks, shared rules, interfaces | Yes |
| `examples/` | Two invented cities, used as test data | Yes |
| `cities/<id>/` | Shareable city packs: `city.json`, `sources.json`, builders for larger data | Yes |
| `workspace/` | The person's preferences, homes, decisions, drafts, keys and private city packs | Never |

`aptsearch.workspace.open_workspace()` creates `workspace/` with its own ignore file. `APTSEARCH_WORKSPACE` moves it elsewhere. A city pack in `workspace/cities/` wins over one in `cities/`, so a real local search can run first and a shareable pack can follow.

## Contracts

All documents carry `schema_version` `"1.0"`. Fields are `snake_case`. Unknown fields are errors.

| Contract | Bundle file | One per | Written by | Read by |
| --- | --- | --- | --- | --- |
| `city` | `city.json` | city | city packs | all |
| `source` | `sources.json` (list) | source | source directory, adapters | adapters, app |
| `source-record` | `source-records.json` (list) | unit and read | adapters, imports | merge |
| `listing` | `listings.json` (list) | home | merge | commute, shortlist, drafts, map |
| `interview` | `interview.json` | script | core | app, assistants |
| `preferences` | `preferences.json` | search | interview | commute, shortlist, drafts |
| `commute` | `commutes.json` (list) | building and destination | commute | shortlist, map, app |
| `resolution` | `resolutions.json` (list) | fact about a home | app | shortlist, drafts, app |
| `shortlist` | `shortlist.json` | search | shortlist | map, app, drafts |
| `draft` | `drafts.json` (list) | message | drafts | app |
| `map-scene` | `map-scene.json` | view | scene builder | 3D map |
| `setup-report` | `setup-report.json` | check | starter | app, command line |
| `building-check` (provisional) | `building-checks.json` (list) | building and dataset | city packs | app |

```
python3 -m aptsearch validate examples/harbor-city
```

checks every file in a folder and how they refer to each other. In code, use `contracts.check(name, doc)` for a list of problems, or `contracts.require(name, doc)` to raise. The schemas are ordinary JSON Schema 2020-12. The rules a schema cannot express are in `aptsearch/contracts.py`, so passing a schema check alone is not enough.

### Conventions

- **Points** are `{"lat", "lng"}`. **Paths and footprints** use GeoJSON order, longitude first.
- **Times** are ISO 8601 with an offset. **Clock times** are `HH:MM` in the city's timezone.
- **Money** is in the city's currency, per month. Nothing converts currencies.
- **Ids** are lowercase. A listing id stays the same for the life of the home.
- **Order of evidence** is the merge's job: an official source before an aggregator, then the newest. The losing claim stays in `observations`, and a live disagreement also goes in `conflicts`.

### Rules shared by several parts

These live in `aptsearch/rules.py`. Call them; do not write them again.

| Function | Decides |
| --- | --- |
| `monthly_cost` | Net or listed rent, as the person chose, plus required fees |
| `option_ok` | Whether one way of travelling is acceptable on a given day: true, false or null |
| `best_option` | The best trip for one destination, and that answer |
| `in_effect` | Whether a closure applies on a day. With no end date, it still does |
| `emphasis` | How the map draws a building |

**Listing status.** When a source with complete coverage stops listing a home, the first miss makes it `unconfirmed` and the second makes it `gone`. A failed or empty read never counts as a miss. `first_seen_at` is when this system first saw the home, not when it reached the market.

**Cost.** `required_fees` is the household total. When a source quotes a fee per leaseholder, keep its words in `fees_note` and record the total as a derived observation. If fees are unknown, the cost leaves them out and the gate's note says so.

**Commutes.** Judge trips on `move_in.latest`, or on the search date when that is null. Each person sets a usual limit and a slowest acceptable time per destination, the modes they accept, and whether one trip may combine modes, such as bike share and a ferry. A trip whose slowest time is unknown cannot pass a slowest-time limit; it stays an open question. Walking to a station does not make a trip a walking commute, but it counts toward `max_walk_minutes`. With no commute document, the answer is null.

**Verdict.** `miss` if any gate is false, `check` if any is null, otherwise `fit`. Only firm limits become gates: budget and qualifying rent when `budget.over_limit` is `rule_out`, lease length when `lease_months.strength` is `must`, floor area when `min_area_strength` is `must`, dates, bedrooms, `areas.only` and `areas.exclude`, excluded homes, and every want or destination marked `must`. Rank by verdict, then score, then listing id.

**Map.** The selected building is `focus`. Buildings with an interested, favorite or visiting home are `interested`. Others still in play are `candidate`, and passed or missed ones are `muted`. Only muted buildings and the surroundings may be drawn smaller or fainter, and `scale_note` must say so whenever heights are reduced. A building with no footprint is a pin, never an invented shape.

### Building outlines

Footprints are a GeoJSON `FeatureCollection`. Each feature has a `Polygon` or `MultiPolygon` and the properties `building_id`, `height_m`, `height_basis` and `source`, with the same meanings as in `map-scene`.

## Interfaces

Python signatures are in `aptsearch/ports.py`: `SourceAdapter.fetch`, `Pipeline.merge`, `CommuteProvider.compare`, `Ranker.shortlist`, `DraftWriter.write` and `SceneBuilder.build`. All take the current time as an argument, so tests are repeatable, and none changes its inputs.

The 3D map is a browser module that takes a `map-scene` and nothing else:

```js
const map = await createMap(element, { scene, tiles })  // tiles: null when offline
map.setScene(scene)
map.select(buildingId | null)
map.on("select" | "hover" | "ready" | "error", handler)  // returns a function that stops listening
map.destroy()
map.available                                            // false without WebGL 2; the list must still work
```

`select` and `hover` events report only what the person did on the map, never calls from code.

### Local API

| Request | Returns or does |
| --- | --- |
| `GET /api/state` | `{city, preferences, sources, listings, commutes, shortlist, drafts}`, with `facts` (where each shown value came from), `freshness` and `trips` |
| `GET /api/scene?building=ID` | `map-scene` |
| `PUT /api/preferences` | Saves valid `preferences`; the shortlist is rebuilt |
| `PUT /api/decisions/LISTING_ID` | `{"interest", "note"}` |
| `POST /api/imports` | One typed home or one exported file; returns counts and the rows it could not read. `mapping` names columns, and `preview: true` saves nothing |
| `POST /api/resolutions` | The person's own answer for one fact about one home |
| `POST /api/resolutions/remove` | Takes that answer back |
| `POST /api/trips` | One trip the person looked up, or a file of them |
| `POST /api/trips/remove` | Removes a trip the person entered |
| `POST /api/refresh` | Reads the automated sources that are due |
| `POST /api/drafts` | `{"kind", "listing_id"}`; returns a `draft`, or 403 when drafts are off |
| `PUT /api/drafts/ID` | Edits a draft or marks it `sent_by_user` |
| `GET /api/setup` | `setup-report` |

Errors are `{"error": "a plain sentence"}`.

## Setup levels

| Level | Needs | Gives |
| --- | --- | --- |
| Barebones | Python | Sample city, interview, typed-in or imported homes, shortlist, drafts, a map from local outlines |
| Full | A city pack with timetable, street graph and outlines, plus any source keys | Automated sources, routed commutes with slowest times, map tiles |

Barebones must work with no network, no key and no Node.js.

## Provisional decisions and gaps

- **Slowest times are the least proven part.** Published timetables give a usual trip. A slowest time needs a missed connection, a service frequency or observed trips, and `worst_basis` records which. Leave it null rather than guess.
- **Mixed bike and transit trips** fit the contract, but no provider computes them yet.
- **The trip home** is not modelled. `commute` covers the way there only.
- **Building checks** are shown beside a home and do not affect its score. A record for the wrong building is easy to fetch, so each check states how it was matched. "No record" does not mean safe.
- **Tours** are only an `interest` value. There is no contract yet for appointments.
- **Learned taste** has no contract. If added, it must stay separate from the score and say how many reactions it used.
- **Alert emails** are read from files the person saves. Whether each portal's terms allow parsing them is an open question, so record it per source.
- **Coverage is unmeasured.** Nothing may claim to show every available home.
- **License.** This repository is released under the [MIT License](../LICENSE). Bundled third-party components and the attribution policy for city-pack data are listed in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

## Changing a contract

Adding an optional field or an enum value is allowed within 1.0, together with an example and a test. Removing, renaming or tightening anything needs a new `schema_version`. Changes since the first draft:

| Change | Reason |
| --- | --- |
| `shortlist` rank order is fixed: verdict, score, id | A home that passes every limit should not sit below one with open questions |
| Optional `listing.feature_details` and `rent.fees_note`, with matching claims | Keeps the source's own words, such as "Juliet balcony" |
| Access method `partner_feed` | Data a building gave written permission to read |
| Optional `budget.over_limit` and shortlist `over_limits` | By default a home over a rent limit stays and is marked. Ruling it out is the person's choice. A rent nobody stated is a question either way |
| New `resolution`, and optional `answered_by` on a gate | A person can settle what sources leave open. The answer is stored apart from observations, so it can be told apart and taken back |
| Optional `lease_months.strength` and `min_area_strength`, with gates `lease` and `size` | A firm lease length or size is the person's choice. Absent means `prefer`, which only moves the score |
| Optional `rent.lease_note` and `size.area_note`, with matching claims | "12 to 18 months" and "about 650" are kept as written instead of being dropped or turned into one number |
| Optional `observation.earlier_reads` | A rent heard twice must not look newer than the terms quoted with it, in whatever order files are imported |
| A bundle with older drafts stays valid | News about a home, or turning drafts off, makes a draft history, not damage. Each fact must still name an observation that states it |
| New `building-check` | Address checks can change a decision |
