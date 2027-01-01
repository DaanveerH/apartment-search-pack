# New York City property and building checks

[Directory](../index.md) · [Listings](listings.md) · [Tenant resources](tenant-resources.md)

**Checked 2026-12-31 UTC** for all entries. Sources cover the five boroughs within each agency's jurisdiction. For a single building, start with [HPD Online and DOB](#manual-checks). For comparisons across buildings, identify the right building first, then use the public datasets below.

## NYC Open Data access

**Ingestion.** The city describes its [public datasets as free](https://www.nyc.gov/site/dcas/reports/dcas-open-data-sets.page). Its [FAQ](https://www.nyc.gov/opendata/get-started/FAQs) allows reuse and warns that some records include personal details. These permissions concern published open data. They do not extend to every city website. Check the [city terms](https://www.nyc.gov/main/terms-of-use) and each dataset's notes. Exclude contact details, narrative text and unit-level identifiers from public outputs.

- **File or API.** Use the city's [filter and export guide](https://www.nyc.gov/opendata/get-started/user-guides/filtering-and-exporting-open-data) or follow the dataset's API link. Keep the dataset ID, reference period and retrieval date. The [Published Data Asset Inventory](https://data.cityofnewyork.us/d/5tqd-u88y) lists the planned frequency and last data update separately. Frequencies below come from that inventory and can change.
- **Authentication.** Basic public Socrata 2.x requests can work without a token and face shared throttling. [SODA 3 query requests](https://dev.socrata.com/docs/endpoints.html) require a valid application token or authenticated user. Use the publisher's current version and [token guidance](https://dev.socrata.com/docs/app-tokens.html). No guaranteed quota was established.
- **What was tested.** A public inventory query and zero-row 2.x requests returned successfully without credentials for the ten tables below, both [lottery tables](listings.md#housing-connect-open-data) and [bike routes](mobility.md#bike-share-and-cycling). Field checks used response headers only. This verifies column names and read access at check time. It does not test row quality, join rates or bulk throughput.

## Match the property

The [city's identifier guide](https://www.nyc.gov/site/buildings/codes/ll97-cbl-faq.page) distinguishes the ten-digit borough, block and lot number (**BBL**) for a tax lot from the Building Identification Number (**BIN**) for a building. A lot can have several buildings. HPD also maintains its own building ID. None of these alone identifies an apartment.

**Conditional** · [NYC Planning GeoSearch](https://geosearch.planninglabs.nyc/) offers [documented search and autocomplete](https://geosearch.planninglabs.nyc/docs/) against the city's Property Address Directory. The examples use no key. Pricing, bulk limits and retention terms were not established. Keep private queries local. Where use is authorized, check ambiguous matches against the borough and building before assigning an ID. A point on a parcel may be far from the usable entrance.

### Public datasets for identity and context

| Ingestion source | Expected refresh | Useful fields and limits |
| --- | --- | --- |
| [Planning · PLUTO](https://data.cityofnewyork.us/d/64uk-42ks) | Quarterly | Compare `bbl`, `numbldgs`, `unitsres`, `yearbuilt` and `numfloors`. [Planning's notes](https://s-media.nyc.gov/agencies/dcp/assets/files/pdf/data-tools/bytes/pluto_readme.pdf) explain how condo lots are consolidated. Lot totals need not describe one structure. |
| [City · BUILDING footprints](https://data.cityofnewyork.us/d/5zhs-2jue) | Weekly | [Building outlines](https://catalog.data.gov/dataset/building) with `bin`, `base_bbl`, `mappluto_bbl` and geometry. Review disagreements between lot fields. An outline cannot establish a unit's view, entrance or floor. |
| [HPD · Buildings](https://data.cityofnewyork.us/d/kj4p-ruqc) | Monthly | Bridge `buildingid` to `bin` and `registrationid` for buildings within [HPD jurisdiction](https://www.nyc.gov/site/hpd/about/open-data.page). Review missing and multiple matches. |
| [HPD · Multiple Dwelling Registrations](https://data.cityofnewyork.us/d/tesw-yqqr) | Monthly | Compare `buildingid`, `registrationid` and `registrationenddate`. Requirements depend on building size and occupancy. A registration does not verify leasing authority. Skip registration contacts. |

## Conditions and construction

| Ingestion source | Expected refresh | How to read it |
| --- | --- | --- |
| [HPD · Complaints and problems](https://data.cityofnewyork.us/d/ygpa-z7cr) | Daily | A complaint can contain multiple problems. Group by `building_id`, count distinct `complaint_id`, and inspect `problem_id`, duplicate flag and separate statuses. These are reports. |
| [HPD · Housing Maintenance Code violations](https://data.cityofnewyork.us/d/wvxf-dwi5) | Daily | Use `buildingid`, `violationid`, `class`, `violationstatus` and `currentstatusdate`. [HPD explains](https://www.nyc.gov/site/hpd/about/open-data.page) what was verified and how open cases are tracked. An old entry can be closed. |
| [HPD · Bedbug reporting](https://data.cityofnewyork.us/d/wz6d-d3jb) | Monthly | Compare the reporting period, `filing_date` and counts by `building_id`. These are historical owner reports. A missing filing or zero count cannot establish current conditions. |
| [NYC311 · Service requests](https://data.cityofnewyork.us/d/erm2-nwe9) | Daily | Covers 2020 onward. Restrict by date, agency and category. [Display labels changed](https://www.nyc.gov/opendata/news/all-news/311-Service-Requests-Updates) to Problem and Problem Detail. API fields remained `complaint_type` and `descriptor` when checked. Requests can overlap HPD cases. |
| [DOB NOW · Approved permits](https://data.cityofnewyork.us/d/rbx6-tga4) | Daily | Examine `bin`, `job_filing_number`, `work_type`, dates and permit status. [Separate datasets](https://catalog.data.gov/dataset/dob-now-build-approved-permits) cover electrical, elevator and limited alteration filings. Approval alone cannot establish work hours or noise. |
| [DOB · Permit issuance](https://data.cityofnewyork.us/d/ipu4-2q9a) | Daily | [BIS permits only](https://catalog.data.gov/dataset/dob-permit-issuance). One job can have several work types. The building field is `bin__` here. Check both systems and compare issuance, expiration and status. |

**Before comparing buildings**, align the time window and confirm the ID match. Distinguish reports, findings and open cases. Consider building size, reporting patterns and missing coverage. A blank result is inconclusive. Avoid a single score that adds these counts together.

## Manual checks

These are public web entry points. No fee or sign-in was presented for the guidance. Transaction costs and account requirements for follow-on services may differ.

- **[HPD Online](https://www.nyc.gov/site/hpd/about/hpd-online.page)** covers housing complaints, violations and property registration. Use it to recheck a current status when an export is older.
- **[DOB building history](https://www.nyc.gov/site/buildings/tenant/get-building-history.page)** directs users to BIS for complaints and older filings and to DOB NOW for newer filings and compliance records. Check both for permitted use and occupancy questions. [DOB NOW public search](https://www.nyc.gov/site/buildings/industry/dob-now-public-portal-faqs.page) needs no account and excludes pre-filing jobs.
- **Flood exposure.** Compare the city's [flood-zone explanation](https://www.nyc.gov/site/floodmaps/maps/overview.page) and [map options](https://www.nyc.gov/site/floodmaps/maps/your-risk.page) with [intense rainfall guidance](https://portal.311.nyc.gov/article/?kanumber=KA-03493). The [stormwater GIS file](https://data.cityofnewyork.us/d/9i7c-xyvv) is a separate **user export** under NYC Open Data rules. The inventory listed annual updates but showed a 2024-07-03 data date at review. Check the map vintage and scenario before using it. Neither map predicts flooding inside a particular home.
