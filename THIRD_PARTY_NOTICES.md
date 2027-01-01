# Third-Party Notices

This repository is licensed under the [MIT License](LICENSE). The MIT License does not replace the licenses of third-party components bundled in the repository or of data used by city packs.

## Runtime dependencies

The runtime has no external package dependencies:

- **Python 3.11 or newer**, using the standard library only. No Python packages are required or vendored.
- **Browser code** is plain JavaScript modules with no npm runtime dependencies and no build step.

## Bundled third-party components

These components are included in the repository and remain under their own licenses.

| Component | Location | License | Copyright |
| --- | --- | --- | --- |
| earcut, polygon triangulation | `visualization/vendor/earcut/` | ISC License | Copyright (c) 2026, Mapbox |
| Instrument Sans, Latin subset (woff2) | `starter/web/fonts/instrument-sans-latin.woff2` | SIL Open Font License 1.1 | Copyright 2022 The Instrument Sans Project Authors |

The full license text ships beside each component: [visualization/vendor/earcut/LICENSE.txt](visualization/vendor/earcut/LICENSE.txt) and [starter/web/fonts/OFL.txt](starter/web/fonts/OFL.txt).

## Optional development and test tools

These tools are not vendored, are not installed by the project and are not needed for the barebones setup. If you install them yourself, each is governed by its own license:

- **`playwright-core`** — optional browser automation for `visualization/tests/browser.mjs` and `starter/tests/browser.mjs`.
- **`axe-core`** — optional accessibility scans used by the same browser tests.
- **Google Chrome** — the browser channel used by the browser tests.
- **Node.js** — used to run the JavaScript tests in `visualization/`.

## City-pack data and attribution

City packs are data, and each dataset keeps its own license. Every entry in a city pack's `datasets` list (see `contracts/city.schema.json`) must record a `license` and carries `attribution`, `url`, `as_of` and `valid_until` fields, which may be `null` where an attribution is not required or a value is unknown. Attributions are carried into each `map-scene` and shown by the 3D map.

- The example cities in `examples/` and the sample in `starter/sample/` are invented for this project and contain no third-party data.
- Public datasets keep their required attribution and license notices in the city pack and in the rendered map.
- Data whose license does not allow redistribution is not committed. Build it locally into the ignored `workspace/` folder, following the city pack rules in [docs/workstreams.md](docs/workstreams.md#city-packs) and the source directory in [docs/sources/index.md](docs/sources/index.md).
- The repository's MIT License does not override the terms of any dataset or source.
