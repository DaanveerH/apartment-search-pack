# Source adapters

The package has no default network client. Importing it, creating a registry and running the tests make no network requests. The caller supplies an [HTTP transport and a clock](../aptsearch/ports.py) in `FetchContext`.

## Before enabling a source

1. Read the [source directory](../docs/sources/index.md) and verify the current publisher documentation, terms, scope and any entitlement. Record the permission basis and review date. For a partner, obtain written approval for the specific endpoint and use. Keep agreements and credentials private.
2. Validate the [source entry](../contracts/source.schema.json) with `contracts.require("source", source)`. The constructor repeats the contract check and requires `access.automated` to be true. Only a permitted documented API, public feed or partner feed can qualify. A valid document cannot establish that consent was actually given.
3. Register one instance per reviewed source. Keep the registry for the lifetime of the refresh process. Use a new reviewed configuration when permission changes. Never fetch a portal page, a sign-in page or an endpoint inferred from browser traffic.

```python
from adapters import HpdBuildings, PartnerFeed, Registry, hpd_source

registry = Registry()
buildings = HpdBuildings(hpd_source())
registry.register(buildings)
assert registry.lookup(buildings.source["id"]) is buildings
assert registry.by_kind("public_dataset") == (buildings,)
```

## Public building checks

[HPD Buildings](../docs/sources/new-york-city/buildings.md#nyc-open-data-access) is a public Socrata 2.x dataset. The [source entry](hpd-buildings.json) uses the directory's review date. The one-request-per-day budget is a local precaution. The publisher offers no guaranteed quota. The inventory is normally refreshed monthly.

Call `buildings.check(context, verified_bins)` with a mapping from local building IDs to seven-digit BIN strings. The city pack must include the source homepage as a dataset URL, a dataset ID and the verified dataset date in `as_of`. The caller is responsible for keeping that date current. Each [building check](../contracts/building-check.schema.json) carries the dataset date, retrieval date, attribution and limitations.

One citywide request selects only `bin` and `buildingid`. The response can be large and is parsed in memory. A single request is limited to 1,000,000 rows. Only the local join sees the requested buildings. One distinct match provides information about identity. Missing or multiple matches remain unknown. Checks never produce rental observations or affect ranking.

## Partner inventory format

The [listing directory](../docs/sources/new-york-city/listings.md#programmatic-listing-access) establishes no unrestricted citywide rental feed. This optional format is for a manager who explicitly agrees to supply it. No live partner or entitlement ships here.

Construct `PartnerFeed(source, endpoint=approved_url)` with a trusted HTTPS feed path on the partner homepage's origin, `access.method` set to `partner_feed`, and an explicit list of approved `coverage.building_ids`. Register the instance and call `fetch(context)`. A snapshot is one JSON object with a boolean `complete` and a `units` array. For example, an invented response is

```json
{
  "complete": true,
  "units": [
    {
      "key": "row-7",
      "building_id": "example-house",
      "claims": {"unit": "7A", "size.bedrooms": 2},
      "status": "active",
      "url": "https://partner.example.org/units/7"
    }
  ]
}
```

Each row requires a unique stable string key, a covered building ID and [claims](../contracts/common.schema.json) including a unit. Omit unstated facts. Optional fields are an explicit [status hint](../contracts/source-record.schema.json) in `status` and a public HTTPS `url`. Contact fields are excluded. A skipped row yields only its position and a reason. The read is complete only if the source and response both declare it, at least one row validates and none are skipped. Never treat failed or empty reads as evidence that a unit disappeared.

## Request and storage rules

- Supply a timezone-aware `now`, a covered city and a transport that performs one GET with no automatic retries, redirects, credential logging or response cache. The transport should raise `Blocked` on 401, 403 and 429. The guard also recognizes these codes from `urllib.error.HTTPError`. Other transport failures become a generic `SourceError`.
- On `Blocked`, stop and show the message. Respect the UTC `retry_at` time. Never switch endpoints or credentials to get around refusal. Consecutive refusals double the delay up to the larger of 30 days and four minimum intervals. Successful transport resets the backoff. A premature call also raises `Blocked` without making a request.
- Every attempted GET consumes the minimum interval and counts toward the rolling 24-hour cap, including failed attempts. State is in memory per instance. A scheduler that restarts or runs multiple workers must coordinate and persist request history and cooldowns before enabling automatic reads across processes.
- Pass only the named `requires_env` values in `context.env`. Missing values raise `NeedsSetup`. HPD uses no key. The partner feed accepts at most one bearer key, sent only in a header. Credential echoes in configuration or decoded JSON stop the read. Stored observation URLs lose queries and fragments. Never include secrets in source documents, URLs, notes, test data or exceptions.
- Adapters write nothing to disk. They carry attribution and retention text in result and observation notes or building-check caveats. Supported retention values are `null` and `"Do not store raw responses."`. Other policies fail closed with `NeedsSetup`. Implement any expiry or deletion obligations in storage before supporting additional policies.

## Adding an adapter

Use one module per source. Pin the permitted method, dataset or feed origin and the smallest documented projection. Fetch a whole area and match privately. Subclass `SourceAdapter` for listings, implement `_parse(data, now)` returning `FetchResult`, and leave transport, validation and rate checks to the base. Override `_headers` only for documented authentication. For other contracts follow the `GuardedSource` pattern in [hpd.py](hpd.py) and validate each result with `contracts.require`. Register explicitly to avoid activating arbitrary source entries.

Test invented responses based on the published format. Cover refusal, malformed and partial responses, scope, attribution, retention, secret echoes and request limits. Run from the repository root with Python 3.11 or newer.

```sh
python3 -B -m unittest discover -s adapters/tests -t .
```
