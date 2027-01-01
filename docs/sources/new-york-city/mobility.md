# New York City transit, routing and bike share

[Directory](../index.md) · [Building checks](buildings.md)

**Checked 2026-12-31 UTC** for all entries. Pick the date, departure window, direction and access requirements first. A station point shows proximity. A useful trip estimate includes the walk to a usable entrance, wait, transfers, ride and final walk.

## Manual trip checks

These public pages are **manual** references. No fee or account was needed to read the guidance. Fares, bookings, app accounts and notification subscriptions are separate.

| Question | Publisher and coverage | What to check |
| --- | --- | --- |
| Will transit run then? | MTA [schedules](https://www.mta.info/schedules), [planned changes](https://www.mta.info/alerts) and [trip planners](https://www.mta.info/guides/apps) for NYC transit and regional rail | Compare a weekday, weekend and return trip. Use TrainTime for Long Island Rail Road and Metro-North. [Email and text alerts](https://www.mta.info/guides/service-alerts) require an account. |
| Is there a step-free path? | MTA [accessible stations](https://www.mta.info/accessibility/stations) and [equipment status](https://www.mta.info/elevator-escalator-status) | Check direction, street entrance, platform and every transfer. An elevator can serve only part of a path. Recheck outages on the travel day. |
| Does the ferry stop there? | NYC Ferry [routes and schedules](https://www.ferry.nyc/routes-and-schedules/), [alerts](https://www.ferry.nyc/service-alerts/) and [accessibility](https://www.ferry.nyc/accessibility-2/) | Confirm the landing and departure. [East River patterns](https://www.ferry.nyc/routes-and-schedules/east-river/) can skip different stops at peak times. Seasonal service, temporary closures and [boarding constraints](https://www.ferry.nyc/about/faq-2-2/) can change the trip. |
| Can I bike both ways? | [NYC DOT Bike Map](https://www.nyc.gov/html/dot/html/bicyclists/bikemaps.shtml), [station finder](https://help.citibikenyc.com/hc/en-us/articles/50429274022413-Finding-a-station) and [ride pricing](https://citibikenyc.com/plans-and-pricing) | Look at facility type, bridge access and direction. Construction may be missing. Confirm an online station at each end. Check the plan, ride duration and e-bike surcharge. |

## Schedules, disruptions and station access

### MTA data feeds

**Ingestion** for published timetables and supported real-time feeds. **Conditional** for account-based services. Use the [MTA developer directory](https://www.mta.info/developers) to obtain the current links and feed-specific documentation.

| Source | Coverage and method | Limits |
| --- | --- | --- |
| Subway schedules | Two static General Transit Feed Specification (GTFS) files. No key indicated. | The regular file omits most temporary changes. The supplemented file is updated hourly and includes many changes for the next seven calendar days. Use one applicable schedule for a given trip. |
| Bus and regional rail schedules | Six bus files, including MTA Bus Company. Separate Long Island Rail Road and Metro-North GTFS. No key indicated. | Bus schedules generally cover the current quarter and omit detours. Railroad files incorporate many changes about 7–10 days ahead. The directory identifies lines supplied by a different operator. |
| [MTA real-time data](https://api.mta.info/) | GTFS Realtime (GTFS-RT) for subway and commuter rail, plus service alerts across modes. Public feed checks succeeded without a key. | The MTA uses some custom protocol extensions. Match to the correct operator, trip and service date. No guaranteed quota, freshness or continuing keyless access established. |
| [Bus Time](https://bt.mta.info/wiki/Developers/Index) | NYC buses. Separate documented real-time APIs. Free developer access requires registration and a key. | Bus alerts in a general feed do not supply vehicle positions or arrival predictions. Approved account access was not tested. |
| [Elevator and escalator feeds](https://www.mta.info/developers/display-elevators-NYCT) | NYC subway station equipment and current outages. MTA directs developers to create an account. | Combine equipment IDs, accessible paths and direction notes. Estimated repairs may change. Exact access entitlements were not tested. |

**Conditions for MTA feeds.** [Feed terms](https://www.mta.info/developers/terms-and-conditions) provide access without charge. If serving others, host the data off MTA servers. Preserve the feed unchanged. A subset can be used. Warn users if real-time information lags by more than one minute. Avoid claims of endorsement, completeness, timeliness or accuracy. Review [separate licensing](https://www.mta.info/doing-business-with-us/licensing-program) before distributing an app or using maps, symbols or branding.

**Schedule changes.** A replacement file can arrive before its service starts. Follow the [MTA transition guidance](https://www.mta.info/developers/gtfs-schedules-transition). Keep the still-valid schedule until the changeover. Do not extend calendars by hand. Apply [GTFS service dates and exceptions](https://gtfs.org/documentation/schedule/reference/) in the operator's time zone. After-midnight times above `24:00:00` can belong to the preceding service day.

### Open NY subway geography

**Ingestion** via published files or the [state developer portal](https://data.ny.gov/developers). The [Open NY terms](https://data.ny.gov/dataset/OPEN-NY-Terms-Of-Use/77gx-ii52) grant revocable use, restrict improper purposes and prohibit unauthorized collection. Use only the published export or API. Check permitted use separately before commercial reuse. The three public 2.x APIs below returned field names on zero-row requests without a key or payment. [Socrata version and token rules](buildings.md#nyc-open-data-access) apply to requests. The state's terms govern its content.

- [Stations](https://data.ny.gov/Transportation/MTA-Subway-Stations/39hk-dx4f/about_data) link `gtfs_stop_id` to `station_id`, directional accessibility and notes. Check for partial service.
- [Complexes](https://data.ny.gov/Transportation/MTA-Subway-Station-Complexes/4ta5-wz5s/about_data) group stations by `complex_id`. A shared complex can include a long transfer.
- [Entrances and exits, 2024](https://data.ny.gov/Transportation/MTA-Subway-Entrances-and-Exits-2024/i9wp-a4ja) includes entrance coordinates, `entry_allowed` and `exit_allowed`. Treat the vintage as a snapshot. Check closures and step-free access separately.

### NYC Ferry

**Ingestion** through [NYC Ferry Developer Tools](https://www.ferry.nyc/developer-tools/). NYC Ferry publishes its own static GTFS, trip updates and service alerts for its routes. Use a separate feed identifier from MTA and other ferry operators. The developer page lists no key, fee, quota or guaranteed refresh interval. Public feed access was observed. Missing predictions leave real-time service unknown.

The developer grant is revocable and nontransferable. Review the [site terms](https://www.ferry.nyc/legal/) alongside it. Limit integration to the supplied tools. Rights to republish raw feeds or reuse site content and marks were not established.

## Bike share and cycling

### Citi Bike

**Ingestion** · [Operator data hub](https://citibikenyc.com/system-data) · [GBFS discovery](https://gbfs.citibikenyc.com/gbfs/2.3/gbfs.json) · [GBFS 2.3 specification](https://github.com/MobilityData/gbfs/blob/v2.3/gbfs.md)

The [operator lists stations](https://help.citibikenyc.com/hc/en-us/articles/50429274022413-Finding-a-station) in Manhattan, Brooklyn, Queens and the Bronx, plus parts of New Jersey. Check the actual station footprint. The live General Bikeshare Feed Specification (GBFS) discovery file and its station and vehicle feeds returned JSON without a key. They advertised version 2.3 and a 60-second cache interval at review. Follow the returned links and the current cache interval (`ttl`) on each feed.

1. Join `station_information` to `station_status` by `station_id`. Check installation, feed time and the station's `last_reported`. Missing or stale reports mean unknown availability.
2. At pickup, verify `is_renting` and a positive count of usable bikes. For a specific type, match `vehicle_types_available` against `vehicle_types`. Do not add electric bikes to a total that includes them.
3. At return, verify `is_returning` and a positive `num_docks_available`. Nominal capacity can include unusable docks. Allow walking time at both ends and identify a backup station. A snapshot cannot guarantee a future bike or dock.

**History.** The same hub links to trip CSVs and [monthly operating reports](https://citibikenyc.com/system-data/operating-reports). Completed rides can describe observed travel times. They omit unsuccessful attempts and cannot reconstruct empty or full stations. File layouts vary and one month can span several CSVs.

**Rights.** The [data license](https://citibikenyc.com/data-sharing-policy) is royalty-free and limited. Use only authorized interfaces. It restricts mining and extraction, standalone redistribution, attempts to identify riders, endorsements and use of marks. Check the license before publishing any derived product. Riding costs are separate.

### NYC DOT bike routes

**Ingestion** · [New York City Bike Routes · `mzxg-pwib`](https://data.cityofnewyork.us/d/mzxg-pwib) follows [NYC Open Data access rules](buildings.md#nyc-open-data-access). The city lists annual updates for this five-borough GIS dataset. Inspect segment geometry, `bikedir`, directional facilities, status and retirement dates. A mapped lane alone cannot establish a connected or currently passable route.

## Routing options

| Source | Method and coverage | Cost, rights and gaps |
| --- | --- | --- |
| [OpenStreetMap via Geofabrik](https://download.geofabrik.de/north-america/us/new-york/index.html) | **Ingestion** · Public New York State PBF extract for walking and cycling networks. Include the full trip area for routes crossing state boundaries. | Public extract, no key or charge shown. [ODbL](https://www.openstreetmap.org/copyright) requires attribution and can impose share-alike obligations for derivative databases. Use [bulk extracts](https://operations.osmfoundation.org/policies/api/) for large jobs. Check missing footways, stairs and access restrictions. |
| [OpenTripPlanner](https://docs.opentripplanner.org/en/latest/Data-Sources/) | **Local routing** · Self-hosted planner for the supplied street and transit network. [Routing modes](https://docs.opentripplanner.org/en/latest/RoutingModes/) include walking and cycling. [GBFS support](https://docs.opentripplanner.org/en/latest/GBFS-Config/) varies by version and vehicle type. | Open-source [software license](https://github.com/opentripplanner/OpenTripPlanner/blob/dev-2.x/LICENSE). Hosting, updates, authentication and input rights remain the operator's responsibility. No hosted NYC service was verified. |
| [Google Routes API](https://developers.google.com/maps/documentation/routes/vehicles) | **Conditional** · Hosted walk, bicycle or transit routing in [supported regions](https://developers.google.com/maps/coverage). NYC route and ferry completeness untested. | [Billing and a key or OAuth](https://developers.google.com/maps/documentation/routes/usage-and-billing) required. Usage is priced by request or matrix element with tier-specific allowances. Follow [storage, attribution and map rules](https://developers.google.com/maps/documentation/routes/policies) and the walking/cycling warning requirement. Avoid sending private endpoints or building a route archive. |

**Hosted routing costs.** Google's [global price list](https://developers.google.com/maps/billing-and-pricing/pricing) showed 10,000 no-cost monthly events for each of Compute Routes Essentials and Compute Route Matrix Essentials, then $5 per 1,000 in the first paid tier. Features can trigger a different tier. A matrix of ten origins and five destinations can count as 50 elements in one request.

For a reproducible comparison, keep the service date, departure window, feed versions and assumptions together. Label scheduled and live estimates separately. If a transfer, accessibility requirement or connection cannot be checked, report that gap instead of substituting straight-line travel time.
