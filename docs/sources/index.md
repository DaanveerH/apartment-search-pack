# Apartment search sources

Choose a city, then a question. The links lead to the publisher, its documentation or a public catalog. Dates record when the evidence was checked in UTC. They do not date a particular listing, route or vacancy.

## New York City, New York, US

Covers the five boroughs. Regional transit and statewide tenant services appear only where they serve NYC. Checked **2026-12-31 UTC**.

| What do you need? | Where to start | What you can use |
| --- | --- | --- |
| Find a market-rate rental | [Listings and alerts](new-york-city/listings.md#manual-discovery-and-alerts) | Browse portals and leasing portfolios. Compare the unit, lease term, recurring fees and concessions. |
| Obtain listing data | [Listing APIs and licenses](new-york-city/listings.md#programmatic-listing-access) | RentCast requires a subscription. REBNY requires a separate license. No unrestricted live citywide feed was verified. |
| Find affordable openings | [Lotteries, re-rentals and waiting lists](new-york-city/listings.md#affordable-housing) | Check Housing Connect for current deadlines. Monthly public data can describe past opportunities. |
| Compare a rent to local benchmarks | [Market context](new-york-city/listings.md#market-context) | Separate asking rents from program benchmarks and individual lease costs. |
| Check a building | [Property and condition records](new-york-city/buildings.md) | Match the lot and building before comparing complaints, violations, permits or flood maps. |
| Estimate a trip | [Transit, routing and bike share](new-york-city/mobility.md) | Combine a walkable street network, date-specific schedules and transfer time. Check disruptions and dock availability separately. |
| Check fees, rent regulation or rights | [Tenant resources](new-york-city/tenant-resources.md) | Use the relevant agency guide. Keep individual histories, applications and reports private. |

### Verification gaps

- **Rental coverage.** No account, paid query or alert subscription was used. The number of distinct, current units covered by each source remains unknown. Compare a promising offer with the direct leasing page before relying on it.
- **Building identity.** Public field names were checked. Match accuracy between city datasets remains unmeasured. Treat a lot with multiple structures as unresolved until the building is identified.
- **Travel.** Published interfaces and selected feeds were checked. No private route was tested. The [East River schedule](https://www.ferry.nyc/routes-and-schedules/east-river/) announced a temporary landing closure beginning January 4, 2027. Recheck affected departures and retire this note when the operator confirms reopening.

## Access labels

| Label | How to use the source |
| --- | --- |
| **Ingestion** | The publisher offers a documented API, feed or bulk data file. Use only the stated interface for the described purpose, subject to its terms. |
| **Conditional** | A programmatic path exists, but needs a key, billing, an agreement or a decision about permitted use. Leave it off until the condition is met. |
| **User export** | The provider offers a user-initiated download. Check the permitted purpose before importing it. An export button alone grants no right to poll or redistribute. |
| **Manual** | Read the page or use its own search, email alerts or app. Keep these out of automated collection, including automated extraction from alerts. |
| **Local routing** | A planner can calculate trips from supplied data. Check the software license and the terms for each input separately. |
| **Hold** | A material fact about access, coverage or rights is unresolved. Use the listed fallback until it is verified. |

A label applies to one access path. A publisher can supply a public dataset and also run a separate application portal. A listing site can accept data from brokers without offering a read API to renters.

**Privacy boundary.** This directory contains public sources and methods only. Keep searches, saved links with filters, exact trip endpoints, user exports, individual records, credentials and correspondence out of it. Do not use personal or protected characteristics to rank homes or areas.

[Add or refresh a city](maintenance.md) · [Copy the city template](template.md)
