# Adding and refreshing a city

[Source directory](index.md) · [City template](template.md)

## Add a city

1. **Establish the boundary.** Name the city, state or province, country and relevant authorities. Require public evidence of coverage for each entry. A national portal, commuter route or nearby bike-share station alone is weak evidence for a new city guide. Describe regional overlap inside the existing guide until a separate city has its own verified sources.
2. **Start with local needs.** Look for current rentals and affordable options, property and condition records, practical ways to estimate trips, and tenant resources. Use official agencies, operators, platform documentation and terms first. Record gaps explicitly when a category is absent or unverified. Do not reuse another city's legal rules, fees or feed IDs.
3. **Verify the entry point.** Open the canonical public link without signing in. Check the publisher, title, geography and intended audience. Prefer a stable catalog ID or developer page to an expiring file link. Strip tracking, session and search parameters. For a dynamic page, say whether you verified the content, only its landing page or only an indexed policy. A successful HTTP response could still be a login screen or a retired service.
4. **Separate access paths.** Use the [access labels](index.md#access-labels) and the decision table below. Link pricing, documentation and applicable terms near the claim. Capture data freshness, coverage limits, authentication, quota, overage exposure, retention, attribution and redistribution where stated. Mark the rest unknown. Separate the cost of data from rent, fares or application charges.
5. **Check the match.** Confirm whether one record represents a listing, unit, floor plan, building, lot, complaint, stop or service day. Look for shared identifiers, duplicates, reporting delays and geographic exclusions. Distinguish observed fields from documented fields. An empty result cannot establish absence.
6. **Write the directory entry.** Start from the template. Keep the city in its own folder if it needs several pages. Add relative links from the [index](index.md) and back. Date each entry in UTC or use a shared date only if all entries were checked together. Leave out raw data, saved searches, private routes, account material and personal identifiers.

## Choose an access path

| Evidence | Classification and next step |
| --- | --- |
| The publisher documents a read API, feed or bulk file and the terms cover this use | **Ingestion** within those limits. Check a small amount of public metadata if permitted. Prefer a schema or zero-row response to a sample containing people. |
| The service requires a key, payment, approval, a license or a property agreement | **Conditional**. State the prerequisites. Documentation alone does not establish access. Avoid signups, spending and authenticated tests during a public review. |
| The provider offers an export button | **User export**. Describe the format, scope and import rights. Keep user files private. Hold import if rights are unclear. |
| The provider offers alerts, newsletters or saved searches | **Manual**. State the channel and account requirements. Treat RSS as a feed only if the publisher documents it and permits the intended reuse. Do not automate email or app extraction. |
| The publisher offers only browsing, a lookup form or a feed for submitting listings | **Manual**. Link to the service. Respect restrictions on copying by hand as well as by software. |
| Documentation conflicts, the link is restricted, or a use right is unclear | **Hold** the affected use. Name the conflict and point to a verified alternative. A public search page may still be useful for reading. |

Use only published interfaces. Stop at a challenge, access denial or rate limit. Never repurpose private endpoints, logged-in traffic, embedded keys or undocumented feeds. Do not send inquiries, subscribe to alerts or submit forms to verify an entry.

## Refresh a city

These intervals are suggested review priorities. A directory review is separate from a feed's polling interval.

| When | What to inspect |
| --- | --- |
| Before relying on a result | Recheck the live vacancy, fees, lottery deadline, legal guidance, actual service date, closure or dock status at the primary source. |
| Monthly and after provider notices | Check listing restrictions, API versions, pricing and quotas, data licenses, schedule transitions and seasonal transport coverage. |
| Quarterly and at a new release | Reopen every source and its terms, including redirects. Compare dataset IDs, field names, last data update, geographic definitions, release vintage and application instructions. Check annual rent orders when issued. |
| Immediately after a broken link, access change or stale feed | Pause the affected use. Record the last successful check and latest attempt separately. Look for an official replacement, update links and record any change in meaning. If there is no verified replacement, leave a dated gap. |

Before changing the check date, verify the page still supports the claim. If only some entries were refreshed, date them individually. Review every relative link and heading, then scan the change for private data, credentials, accidental contact details, tracking URLs and copied records. Avoid bulk link checks on sites that restrict automation.
