# Apartment Search System

**Which homes are worth a visit, and what do you still need to ask?**

This started as a dashboard for a search across a few neighborhoods. It checked individual buildings’ leasing pages, tracked asking rents and mapped each person’s trip door to door. The goal here is to make that workflow portable, one city at a time.

![Interactive 3D view of Williamsburg, Brooklyn and the Domino Sugar Refinery in Day mode, showing the brick refinery shell, barrel-vaulted glass dome crown, Williamsburg Bridge, East River, transit route, and fictional shortlisted homes.](docs/media/brooklyn-domino-day.png)

*Live 3D Williamsburg, Brooklyn & Domino Sugar Refinery sample (illustrative geography, fictional listings and journeys).* Also see the [concept route art](docs/media/two-routes.svg), [concept film (36 seconds, silent MP4, 7 MB)](docs/media/concept.mp4), and [text version with scene descriptions](docs/media/concept.md).

**Available now** · [Run the local sample](#try-it) with fictional listings, ranked homes, precomputed trips and a 3D map. The original dashboard and its private records stay separate.

**In development** · Live listing discovery and routing for new cities still need permitted sources, street data and timetables.

## What if you miss the ferry?

In this fictional search, the renter can spend **$1,900 a month including required fees**. The trip to the studio should take at most 30 minutes on a typical morning and 40 minutes after one missed departure.

| Home | Listed rent | Typical trip | After one missed departure |
| --- | ---: | ---: | ---: |
| A · Ferry | $1,720 | 22 min | 48 min |
| B · Tram | $1,840 | 28 min | 36 min |

A saves $120 in monthly rent and six minutes on a good morning. Miss the ferry and the wait adds 26 minutes. Miss the tram and it adds eight. **B makes the shortlist**, pending confirmation of availability and fees. Only $60 remains before the monthly limit.

The [worst-case comparison](docs/media/commute-comparison.svg) models one missed departure. A full service outage needs a separate fallback route.

## How a search should work

1. **Start with the city.** Find leasing pages, public records and transit data in the [source directory](docs/sources/index.md). Record coverage and check dates. Automate only where permission is documented.
2. **Interview the household.** Separate firm limits from preferences. Does the budget include fees? Would a shared garden do? Where does each person need to arrive, and by when?
3. **Compare whole trips.** Count walking, waiting and transfers. Compare walking, cycling, transit and mixed routes. Check service changes for the move date. Leave the worst case unknown when there’s no evidence for it.
4. **Shortlist with reasons.** Merge duplicate ads, preserve conflicting claims and separate rent from discounts and fees. A failed refresh never rules out a home. The [listing rules](core/listings.py) require two consecutive omissions from a complete, nonempty inventory before marking it gone.
5. **Explore the buildings.** See which units share a building and trace routes from the shortlist to each destination.
6. **Draft only on request.** Turn open questions into a message the renter can edit and send personally. Saving a home never authorizes contact.

> **Optional draft for B**
>
> Could you confirm all required monthly fees and whether the apartment is still available?

## A city view you can reuse

![Interactive 3D view of Williamsburg, Brooklyn and the Domino Sugar Refinery in Dusk mode, with illuminated skyline windows, glowing glass dome crown, Williamsburg Bridge, and shortlisted buildings raised to full height.](docs/media/brooklyn-domino-dusk.png)

The [3D viewer](visualization/README.md) reads a [map scene](visualization/demo/data/map-scene.json) with building outlines, places and routes — swap the scene to change cities. Highlighted homes stay at true height while surrounding blocks can be scaled down so shortlisted buildings stand out (illustrated in [city-focus.svg](docs/media/city-focus.svg)). The underlying heights stay intact, and a flat plan is available without WebGL 2.

## Buildings authored in code

![Code-modeled city in daylight: a brick industrial works with a tiered glass vault, rows of brick and plaster houses with cornices and water towers, glass towers, trees, lamps, piers and a rippled river, all generated from the sample footprints and heights.](modeling/demo/media/code-modeled-city-day.jpg)

The [modeling module](modeling/README.md) builds detailed 3D architecture from code instead of flat footprints: a small geometry kernel (boxes, extrusions, lathes, sweeps, transforms, merge), per-corner vertex painting, projected UVs, baked vertex ambient occlusion, seeded procedural textures, and parametric generators for row houses, blocks, rooftop water towers, street trees, lamps, a tiered vault-dome works and a suspension bridge. Cities stay data: the generators take dimensions, materials and seeds, and the [demo scene](modeling/demo/scene.js) reads the same sample footprints and heights as the starter.

```sh
python3 -m http.server 8000 --bind 127.0.0.1    # then open http://127.0.0.1:8000/modeling/demo/
```

The demo renders a waterfront city of about 206,000 triangles in a self-contained WebGL 2 viewer with day and dusk lighting (lit windows and lamps glow at dusk), orbit and zoom, and no image files or network requests. The [Clay Engine notes](modeling/docs/clay-engine-notes.md) record how its code-first approach maps onto this module. Run `node --test modeling/tests/*.test.mjs` for the offline geometry, paint, generator, texture and scene checks.

## Try it

### Barebones setup

You’ll need **Python 3.11 or newer** and a local copy of this project. Open [Start.command](starter/Start.command) on macOS or [Start.bat](starter/Start.bat) on Windows. You can also start from the repository root with this command.

```sh
python3 -B starter/start.py
```

The [starter](starter/) opens a Williamsburg, Brooklyn waterfront sample (including the Domino Sugar Refinery and Williamsburg Bridge) with fictional listings in your browser. Select a building to see its routes, then try tightening a commute limit. The sample needs no accounts, API keys or network access. It saves your changes in `workspace/sample-search/`. Press Ctrl+C in the terminal to stop.

**Without running anything**, read the [Harbor City preferences](examples/harbor-city/preferences.json) and find the home marked `check` on the [shortlist](examples/harbor-city/shortlist.json). Its trip usually takes 29 minutes, but availability and the slowest trip are unconfirmed. The film uses a separate fictional example.

### With an assistant

Use the [agent guides](docs/agents/index.md) or pick a [skill](skills/) for a single task, such as the [preference interview](skills/apartment-intake/SKILL.md) or [draft review](skills/apartment-drafts/SKILL.md). These instructions don’t register themselves or grant account access. Try fictional data first. Keep addresses and contact details out of shared conversations.

### Technical setup

Run the following offline checks from the repository root. They use the Python standard library.

```sh
python3 -B starter/start.py --check
python3 -B -m aptsearch validate examples/harbor-city examples/lindenstadt
python3 -B -m core demo
```

The first check reports sample and real-city readiness separately. Both example folders should validate. The demo runs a fictional search through the core logic. You can also [reproduce the film’s commute comparison](docs/media/concept.md#reproduce-the-commute-comparison) and change the time limit.

For a private search, keep a folder under the ignored `workspace/` with `city.json`, `preferences.json` and `listings.json`. The [starter guide](starter/README.md#set-up-your-own-search) creates one from a small city file, then adds homes from an export and trips you’ve looked up. Each fact keeps its source and date. You can check the folder against the [data contracts](contracts/) at any time.

The [New York City pack](cities/new-york-city/) includes public city metadata and a source directory. The [source adapters](adapters/) support HPD building checks and permissioned partner feeds. No live rental feed is included.

See the [architecture](docs/architecture.md) for city packs, source permissions and trip data, and the [workstreams](docs/workstreams.md) for remaining integration work.

## Testing and CI

Every check runs offline with the Python standard library and Node’s built-in test runner. From the repository root:

```sh
python3 -B -m unittest discover -s tests/contracts
python3 -B -m unittest discover -s core/tests -t .
python3 -B -m unittest discover -s starter/tests
python3 -B -m unittest discover -s cities/tests -t .
python3 -B -m unittest discover -s adapters/tests -t .
(cd visualization && node --test tests/*.test.mjs)
(cd modeling && node --test tests/*.test.mjs)
python3 -B -m aptsearch validate examples/harbor-city examples/lindenstadt docs/agents/examples starter/sample cities/new-york-city
python3 -B starter/sample/build.py --check
python3 -B starter/start.py --check
```

The [CI workflow](.github/workflows/ci.yml) runs these on push and pull requests across Ubuntu and macOS with Python 3.11 and 3.12 and Node 20 and 22. It also runs a hygiene check that rejects tracked `.local-research/` or `workspace/` paths and hardcoded home-directory paths. Browser tests need Chrome and an existing `playwright-core`; they are optional and not run in CI. See the [visualization checks](visualization/README.md#test) and the [starter developer notes](starter/README.md#for-developers).

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md) covers the local-only privacy boundary, offline tests, adding city packs and permission-first source adapters, and the ownership rules in [docs/workstreams.md](docs/workstreams.md). Contributions are accepted under the [MIT License](LICENSE).

## Security

The app listens on `127.0.0.1` only, refuses non-local `Host` and `Origin` headers, and blocks outbound requests with a strict Content Security Policy. Source keys come only from environment variables named in `requires_env` and are never stored or printed. Please report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

## License

This project is released under the [MIT License](LICENSE). Bundled third-party components, optional test tools and the attribution policy for city-pack data are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
