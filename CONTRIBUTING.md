# Contributing

Thanks for helping. This project is local-first, offline-first and built around a small set of contracts. Read [docs/architecture.md](docs/architecture.md) first, then [docs/workstreams.md](docs/workstreams.md) for who owns which path.

## Privacy boundary

- The repository holds code, public sources and invented sample data only.
- Never commit real people, addresses, budgets, listings, saved portal pages, photos, exports, saved searches, keys or correspondence. Real data belongs in the ignored `workspace/` folder; research notes belong in `.local-research/`, which is also ignored and must never be tracked.
- Do not put hardcoded home-directory paths in public files.
- Do not add city names, currencies, transit lines or landmarks to code. Cities are data.

## Offline tests

Every check must run with no network, using the Python standard library and Node's built-in test runner. From the repository root:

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

The [CI workflow](.github/workflows/ci.yml) runs these checks on push and pull requests on Ubuntu and macOS with Python 3.11 and 3.12 and Node 20 and 22, together with a hygiene check that rejects tracked `.local-research/` or `workspace/` paths and hardcoded home-directory paths. Browser tests need Chrome and an existing `playwright-core`; they are optional and are not part of CI.

## Contracts and shared rules

- A contract change goes through the Foundation workstream, with an example, a test, and an entry in [docs/architecture.md](docs/architecture.md).
- Rules shared by several parts live in `aptsearch/rules.py`. Call them; do not copy them.
- Tests and sample data stay inside the owning workstream's folder.

## Adding a city pack

- A city pack lives in `cities/<id>/` and is data and builders only. A new city must not need a code change.
- Follow the `city` contract in `contracts/`, the source directory in [docs/sources/index.md](docs/sources/index.md) and the guide for [adding and refreshing a city](docs/sources/maintenance.md).
- Every dataset has a license, an attribution where one is required, a date and an end date for timetables. Data whose license bars republishing is built locally by the user into `workspace/`, never committed.
- Lookups fetch a whole area and match on this computer. Rental notes are dated and link to their source.
- Pack tests run in CI from `cities/tests/`.

## Adding a source adapter

- One module per source that may be read automatically. Start from the source directory entry and [docs/workstreams.md](docs/workstreams.md#source-adapters).
- Permission first: automate only a documented access method whose terms were read and whose review date is recorded. Do not use addresses found by watching a website load its own data, pages behind a sign-in, or anything the terms forbid.
- A source without a valid `source` entry cannot run. On HTTP 401, 403 or 429, raise `Blocked`, record it and back off; never try another way in.
- Keys come only from the environment variable names listed in the source's `requires_env` and must never appear in notes, errors, URLs or output.
- Tests use invented responses written from the published documentation, not saved pages. Adapter tests run in CI from `adapters/tests/`.

## Ownership

Each path has one owner in [docs/workstreams.md](docs/workstreams.md). Need a change elsewhere? Ask its owner. Imports follow the "Reads" column of that table: import only from `aptsearch`, your own folder and the folders you may read.

## Submitting changes

- Keep changes focused and include offline tests for them.
- Run the checks above locally before opening a pull request.
- By contributing, you agree that your contribution is licensed under the [MIT License](LICENSE).
