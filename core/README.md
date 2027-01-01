# Core

Turns exports and typed-in facts into listings, answers into preferences, and both into a shortlist, message drafts and a map scene. It needs only Python 3.11 and the rest of this repository. It opens no network connection and cannot send a message.

```
python3 -m core demo                              # the whole flow on invented data
python3 -m core demo --out FOLDER                 # also save the documents
python3 -m core check-file YOUR-EXPORT.csv --city CITY.json --exported-at 2026-12-30    # the day you exported it; later dates are refused
python3 -m unittest discover -s core/tests -t .   # tests, offline
```

Run these from the repository root.

## Using it

Everything takes and returns plain documents that satisfy [`contracts/`](../contracts). The current time is always an argument with a timezone, and no function changes what it is given. Where to keep the documents is up to the caller.

```python
from aptsearch.ports import FetchContext
import core

# Interview
script = core.script_for(city)                                  # interview document with this city's choices
core.remaining(script, answers, city)                           # required or unreadable answers: [{section, item, question, prompt, problem}]
preferences = core.to_preferences(script, answers, city, now)   # raises core.Incomplete, which has .problems

# Listings
pipeline = core.Listings(city, sources)
source = core.user_source("my-export", "Homes I saved", city)
adapter = core.ExportFile(source, exported_at="2030-01-09", mapping={"Miete": "rent.gross"})
listings, changes, health = core.check_source(pipeline, listings, adapter, FetchContext(now, city, {}, files=[path]), previous_health)

typed = core.user_source("typed-in", "Added by hand", city, "manual_entry")
result = core.manual_entry({"address": "1 Pier Street", "unit": "9", "rent": "$2,900"}, typed, city, now)   # ValueError explains a bad value
listings, changes = pipeline.merge(listings, result, typed, now)

# Commutes the person looked up; None means not measured, so store nothing
commute = core.LookedUpTrips(trips, now).compare(city, listing["building"], destination)

# The same, kept and replaceable: typed in, or a CSV or JSON file with one way to a row
trip = core.read_trip({"building_id": ..., "destination_id": ..., "looked_up_on": "2030-01-08", "legs": [{"mode": "walk", "minutes": 4}, ...],
                       "worst_minutes": 40, "worst_basis": "missed_connection"}, city, preferences, listings, now)      # ValueError explains a bad value
trips, problems = core.read_trip_file(path, city, preferences, listings, now)
saved, commutes = core.add_trips(saved, commutes, [trip, *trips], city, preferences, now)
saved, commutes = core.remove_trip(saved, commutes, building_id, destination_id, option_id, city, preferences, now)

# Shortlist
shortlist = core.Shortlist(health={h["source_id"]: h for h in healths}).shortlist(city, preferences, listings, commutes, decisions, now, changes)

# The person's own answer where sources disagree or are unclear; `resolutions` is a list the caller keeps
answer = core.settle(listing, "size.area", "640", "asked", "2030-01-09", city, now)     # ValueError when it is not one sure number
resolutions = core.keep_answer(resolutions, answer)                                      # remove_answer(resolutions, listing_id, field) takes it back
core.answers(listing, resolutions, city, now)                                            # whether each still holds, and why not
# pass resolutions= to Shortlist.shortlist and Drafts.write

# Drafts
draft = core.Drafts(city).write("tour_request", preferences, listing, now, times=["Saturday morning"])      # PermissionError while drafts are off
draft = core.mark_ready(draft, listing)                         # ValueError when a stated fact has changed
draft = core.mark_sent(draft, preferences, city, now)           # only when the person says they sent it
core.due_follow_ups(drafts, listings, preferences, city, now)   # pass one as follows= to write the follow-up

# Map
scene = core.Scenes(preferences).build(city, listings, shortlist, commutes, footprints, selected_building_id, now)
core.unplaced(listings)                                         # homes with no location, to list beside the map
```

`Listings`, `LookedUpTrips`, `Shortlist`, `Drafts` and `Scenes` implement `Pipeline`, `CommuteProvider`, `Ranker`, `DraftWriter` and `SceneBuilder` from `aptsearch/ports.py`. Extra arguments are optional.

`core.field_provenance(listing, sources)` gives the source, date and link behind each shown value. `core.stated(listing, "size.area", now)` says whether a floor area or lease length can be relied on, and why not. `core.provisional(listing, now)` says when a home is known only from saved files. `core.lapsed_terms(listing)` gives the net rent, concession or fees that went with an earlier rent. `core.freshness(listing, now)` says when any source last saw the home, and `core.trip_freshness(day, now, city)` how old a looked-up trip is. `core.column_fields(path, mapping)` shows how a file's columns would be read. `core.judge(...)` explains one commute.

## Shapes that have no contract yet

| Shape | Form |
| --- | --- |
| Answers | `{section id: {question id: answer}}`, or a list of those for a section that repeats. See `fixtures/answers.json`. |
| Decisions | `{listing id: {"interest", "note"}}` |
| Source health | `{"source_id", "status", "last_attempt_at", "last_ok_at", "failures", "message", "skipped"}`, status `ok`, `error`, `blocked` or `needs_setup` |
| Saved trip | `{"building_id", "destination_id", "option_id", "looked_up_on", "option"}`, where `option` is one from the `commute` contract |
| Looked-up trip | See `fixtures/trips.json` and `make_option` in `commute.py` |

## More

- [How it decides](docs/decisions.md): failed checks and gone homes, unknowns, freshness, commutes, scores and drafts
- [Proposed contract changes](docs/contract-proposals.md)
- [Sample files](fixtures/README.md)
