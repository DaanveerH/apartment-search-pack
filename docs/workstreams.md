# Workstreams

Who owns which files, what each part must deliver, and how to tell that it is done. Contracts and shared rules are described in [architecture.md](architecture.md).

## Ownership

| Workstream | Owns | Reads |
| --- | --- | --- |
| Foundation | `contracts/`, `aptsearch/`, `examples/`, `tests/contracts/`, `pyproject.toml`, `.gitignore`, `.github/`, `LICENSE`, `THIRD_PARTY_NOTICES.md`, `CONTRIBUTING.md`, `SECURITY.md`, `docs/architecture.md`, `docs/workstreams.md` | |
| README and media | `README.md`, `docs/media/`, `assets/` | `examples/` |
| Source directory | `docs/sources/` | `source` |
| Assistant guides | `docs/agents/`, `skills/` | all contracts |
| Core | `core/` | `aptsearch/`, `examples/` |
| Visualization | `visualization/` | `map-scene` |
| Starter | `starter/` | `core/`, `visualization/`, `adapters/`, `cities/` |
| Source adapters | `adapters/` | `source`, `source-record`, `docs/sources/` |
| City packs | `cities/` | `city`, `building-check` |

Rules:

- Each path has one owner. Need a change elsewhere? Ask its owner.
- Tests and sample data stay inside the owner's folder.
- A contract change goes through Foundation, with an example and a test, and is listed in architecture.md.
- Import only from `aptsearch`, your own folder and the folders in your "Reads" column. `core/` never imports `starter/` or `adapters/`.
- No real people, addresses, budgets, listings, saved portal pages or photos anywhere in the repository. Real data goes in `workspace/`.

## Core

Merging, interview, commutes, shortlist and drafts, all offline.

Delivers `Pipeline`, `CommuteProvider`, `Ranker`, `DraftWriter` and `SceneBuilder` from `aptsearch/ports.py`; the full interview script; and readers for CSV exports and typed-in facts that return a `FetchResult`.

Done when:

- Every returned document passes `contracts.require`, and both example cities run end to end with no network.
- Merging the same records twice changes nothing. "Apt 4B", "#4b" and "4B" match; "3B" and "3C" are never merged automatically.
- An empty or failed read marks nothing gone. Two misses from a complete source do.
- A disagreement on rent keeps both claims and adds a `conflicts` entry.
- Skipped interview questions appear in `assumptions`.
- Cost, dates and commute gates come from `aptsearch/rules.py`.
- The writer refuses while drafts are off, asks about unknowns, lists each fact it states in `facts_used`, and never mentions income, employer or workplace.
- Nothing in `core/` opens a network connection.

## Visualization

A 3D city map for any `map-scene`.

Done when:

- It draws both a city with tiles and one with only local outlines.
- Interested and focused buildings keep true height and full color; muted ones and the surroundings follow `surroundings`. `scale_note` and `attributions` are visible.
- `confirmed: false` looks different from a confirmed home without relying on color. A missing footprint is a pin.
- It works by keyboard, respects reduced motion, and reports `available: false` without WebGL 2.
- No city name, coordinate or landmark is written in the code.

## Starter

One click to a working local search, and the app that joins the parts.

Done when:

- One action on a clean checkout opens the sample city with only Python installed.
- The local API matches architecture.md, listens on `127.0.0.1` only, and rejects other hosts and origins.
- A setup command prints a valid `setup-report`, naming what the full level still needs and how to get it. It installs nothing and never prints a key.
- Personal data goes only to the folder from `open_workspace()`.
- The list, shortlist and drafts still work when the map cannot start.

## Source adapters

One module per source that may be read automatically.

Done when:

- Each adapter has a `source` entry that passes validation with `automated: true`, and a source without one cannot run.
- 401, 403 and 429 raise `Blocked`, and the wait before the next try grows.
- Keys come only from the names in `requires_env` and never appear in notes, errors or URLs that get stored.
- Tests use invented responses written from the published documentation, not saved pages.
- Attribution, retention and request limits from the source entry are enforced.

Not accepted: addresses found by watching a website load its own data, pages behind a sign-in, or anything the terms forbid. Use a link, an export, a saved alert, or ask for written permission.

## City packs

Done when:

- A pack is data and builders only, and a second city needs no code change.
- Every dataset has a license, an attribution where one is required, a date, and an end date for timetables.
- Data whose license bars republishing is built locally by the user, not committed.
- Lookups fetch a whole area and match on this computer.
- Rental notes are dated and link to their source.

## Source directory

Done when each entry gives the access method, whether it is permitted, the documentation and terms pages, the review date, and what is still unknown. The wording must allow someone to write the matching `source` entry without guessing.

## Assistant guides

Done when each skill reads and writes the contracts, works from a pasted description when the assistant has no file access, and keeps drafts off until the person turns them on.

## Order of work

1. Core and Visualization, in parallel, against `examples/`.
2. Starter joins them with the sample city.
3. A private city pack in `workspace/cities/` runs a real local search. Fix what it exposes.
4. Move the parts that hold no personal choices into a shareable pack in `cities/`, then add a second city.
5. Source adapters, one documented source at a time.

## Checks before any release

- `python3 -B -m unittest discover -s tests/contracts`, `core/tests`, `starter/tests`, `cities/tests`, and `adapters/tests` all pass, and `node --test tests/*.test.mjs` passes in `visualization/`.
- `python3 -B -m aptsearch validate examples/harbor-city examples/lindenstadt docs/agents/examples starter/sample cities/new-york-city` passes, and `python3 -B starter/sample/build.py --check` reports that the sample matches its builder.
- `python3 -B starter/start.py --check` reports readiness without installing anything or printing a key.
- The [CI workflow](../.github/workflows/ci.yml) runs these checks on push and pull requests across Ubuntu and macOS with Python 3.11 and 3.12 and Node 20 and 22, plus a hygiene check.
- A scan of files and history finds no personal details, no tracked `.local-research/` or `workspace/` paths, and no hardcoded home-directory paths in public files.
- The MIT [LICENSE](../LICENSE) is present, and [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md) covers bundled third-party components, optional test tools and data attribution for city packs.
