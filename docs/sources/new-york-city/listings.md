# New York City rental listings

[Directory](../index.md) · [Building checks](buildings.md) · [Tenant resources](tenant-resources.md)

**Checked 2026-12-31 UTC** for every source below. Coverage is NYC unless narrowed in an entry. Public documentation and landing pages were reviewed without signing in. No listing availability, subscriber entitlements or alert delivery was tested.

For an apartment available soon, start with a portal and the leasing company's own public inventory. For affordable housing, check the [live lottery and re-rental channels](#affordable-housing). For bulk work, start with the [documented access paths](#programmatic-listing-access).

## Programmatic listing access

### RentCast · Conditional

[Long-term rental search](https://developers.rentcast.io/reference/rental-listings-long-term) · [Coverage and freshness](https://developers.rentcast.io/reference/property-listings) · [API terms](https://www.rentcast.io/terms-api)

- **Scope.** US residential offerings, including multifamily rentals. The API distinguishes active and inactive listings and returns asking rent, status and dates. The provider describes daily updates and a typical 12–24 hour delay for new listings. NYC unit coverage and accuracy by borough are unmeasured. The data does not come directly from an MLS.
- **Access.** [Account, active plan and API key](https://developers.rentcast.io/reference/getting-started-guide) required. The [Developer price](https://www.rentcast.io/api) was 50 free requests per month, then **$0.20 per additional request**. RentCast [does not enforce a hard monthly cap](https://developers.rentcast.io/reference/billing-and-pricing). Enforce a request budget locally. The [rate limit](https://developers.rentcast.io/reference/rate-limits) is 20 requests per second per key. Search pages contain up to 500 results.
- **Use.** The license permits storage and analysis subject to its restrictions, including safeguards against unauthorized collection. Limit fields to those needed for comparison. Omit contact fields. Test geographic completeness before relying on a city filter. A listing marked active can already be leased.

### REBNY Residential Listing Service · Conditional

[NYC service and participating firms](https://www.rebny.com/rls/) · [Feed types and licensing](https://www.rebny.com/rls-technical-solutions/)

The service shares exclusive listings among participating residential brokerages. An approved provider or direct license is required. Brokers and agents can sign in to apply. Partners follow a separate licensing process. Fees, credentials and permitted fields depend on the agreement. Reciprocal public display (IDX), registered-user display (VOW) and internal feeds have different audiences. **Hold without a license** covering the proposed use. Independent or unlisted rentals may be absent.

### Property manager integrations · Conditional

These are possible routes for an authorized partnership. Coverage extends only to participating properties included in the agreement. No particular NYC portfolio or right to aggregate its inventory was established.

- **Engrain SightMap.** The [partner documentation](https://developers.sightmap.com/docs/getting-floorplan-unit-expense-data) covers floor plans, units and expenses at property, layout and unit level. The [license](https://www.engrain.com/license-terms-and-conditions) ties access to an approved product and key, restricts access to authorized staff and sets fees by agreement. Viewing a leasing map grants no API access.
- **Yardi RentCafe.** The [integration program](https://www.yardi.com/company/become-an-integration-partner/) requires an existing RentCafe client relationship and describes annual fees by integration. [API terms](https://resources.yardi.com/legal/rc-api-tou/) limit data exchange to the agreed purpose for shared clients. Confirm fields, credentials, price and display rights in the agreement.

### Housing Connect open data

**Ingestion for historical analysis.**

[By lottery · `vy5i-a666`](https://data.cityofnewyork.us/d/vy5i-a666/about_data) · [By building · `nibs-na6y`](https://data.cityofnewyork.us/d/nibs-na6y/about_data) · [HPD scope](https://www.nyc.gov/site/hpd/about/open-data.page) · [Catalog exclusions](https://catalog.data.gov/dataset/advertised-lotteries-on-housing-connect-by-lottery)

The city publishes **monthly** data on advertised opportunities since July 2020. Use [NYC Open Data exports or its API](buildings.md#nyc-open-data-access) and filter by development type. The lottery table includes start and end dates. A lottery can span several buildings. Join on `lottery_id` and count each lottery's total units once. Mini-lotteries and Mitchell-Lama waiting-list lotteries are excluded from these tables. Verify deadlines and eligibility on Housing Connect itself.

## Manual discovery and alerts

Treat these as **manual** sources. Browse in the provider's interface and use its own alerts. Public entry pages showed no browsing charge. Account prices are unknown unless specified below. No third-party read API, reusable listing export or current authorized RSS feed was verified for these pages. A [broker publishing feed](https://streeteasy.com/industry-hub/how-a-listing-makes-its-way-to-streeteasy) sends listings *to* a portal.

| Source and coverage | Access and best use | Limits |
| --- | --- | --- |
| [StreetEasy](https://streeteasy.com/for-rent/nyc) · NYC | Public search. [Sign in for saved-search email](https://support.streeteasy.com/hc/en-us/articles/360024630671-StreetEasy-Search). Compare unit history and fee breakdowns. | [Zillow Group terms](https://www.zillow.com/corporate/terms-of-use/) cover StreetEasy and prohibit automated queries. A price can omit fees. |
| [Zillow](https://www.zillow.com/new-york-ny/rentals/) · NYC within a national portal | Public search. [Saved searches](https://zillow.zendesk.com/hc/en-us/articles/213395508-Saved-Searches-and-Saved-Homes) and [email subscriptions](https://zillow.zendesk.com/hc/en-us/articles/16115195331091-Email-types-consumers-can-receive) use account settings. | Same group terms. Cross-posts can represent one vacancy. No separate alert price verified. |
| [Apartments.com](https://www.apartments.com/new-york-ny/) · NYC inventory | Compare property pages and floor plans. A [free account](https://renterhelp.apartments.com/article/250-how-do-i-keep-track-of-listings-that-interest-me) enables favorites and saved-search notifications. | [Terms](https://www.apartments.com/grow/about/terms-of-service) restrict copying and unauthorized automated access. A floor plan can cover several units. |
| [Realtor.com](https://www.realtor.com/apartments/New-York_NY) · NYC inventory | Public web for a second look at price and availability. No browsing fee shown. | [Terms](https://www.realtor.com/terms-of-service/) require express written permission for automated access. Rental alert details unverified. |
| [Listings Project](https://www.listingsproject.com/real-estate/new-york-city/rentals) · NYC rentals and shares | [Free membership](https://www.listingsproject.com/membership) includes weekly browsing and a newsletter. Supporting membership offered early access at $6.99 per month. | [Terms](https://www.listingsproject.com/terms-of-use) prohibit both manual and automated extraction. Read in place. |
| [Leasebreak](https://www.leasebreak.com/) · NYC and nearby markets | [Free search and registration](https://www.leasebreak.com/faq), optional premium features. Useful for assignments, sublets, shares and shorter terms. | [User-posted listings](https://www.leasebreak.com/terms-and-conditions). Verify the right to sublet or assign, remaining term and any approvals. Reuse rights unverified. |
| [Craigslist New York](https://newyork.craigslist.org/) · metro area | Use the housing categories. [Account-based email alerts](https://www.craigslist.org/about/help/account/features/alerts) can include edits and reposts. | [Terms](https://newyork.craigslist.org/about/terms.of.use/en) restrict collection and third-party tools. Check jurisdiction, authenticity and duplication. No alert fee verified. |

### Direct leasing portfolios

Each covers its own buildings only. These are public entry pages. An application or tour is a separate action. No renter-facing read license or search charge was established.

- [TF Cornerstone](https://tfc.com/availabilities) offers NYC availability search. Its [terms](https://tfc.com/terms) restrict use to personal purposes and prohibit automated monitoring.
- [Two Trees](https://www.twotreesny.com/availabilities) covers Brooklyn and Manhattan. Check the residential category and unit-specific date. Automated access terms are unresolved.
- [Related Rentals](https://www.relatedrentals.com/apartment-rentals/new-york-city) lists its NYC portfolio, including Manhattan. Check the [site terms](https://www.relatedrentals.com/terms-use) before any reuse.

**Verification limit.** The TF Cornerstone and Two Trees pages rely on interactive rendering. Only their landing pages and indexed public descriptions were verified. The TF Cornerstone restrictions above were visible in indexed first-party terms. Recheck the live text before relying on it.

## Affordable housing

These are **manual** discovery and application resources. Read the current notice for household eligibility, deadlines, tenure and how to apply. Do not collect applicant information.

| Source | NYC coverage and access | What to verify |
| --- | --- | --- |
| [Housing Connect](https://housingconnect.nyc.gov/PublicWeb/) · [HPD guide and email updates](https://www.nyc.gov/site/hpd/services-and-information/housing-connect-rentals.page) | Five-borough rentals, re-rentals and homeownership opportunities. Online applications use NYC.ID. [NYC311](https://portal.311.nyc.gov/article/?kanumber=KA-01966) says applying for city-subsidized affordable housing is free. | Select rentals and check the actual notice, household size, income band and closing date. [Selection can take months](https://access.nyc.gov/programs/nyc-housing-connect/). |
| [HPD re-rentals](https://www.nyc.gov/site/hpd/services-and-information/find-affordable-housing-re-rentals.page) and [HDC re-rentals](https://www.nychdc.com/find-re-rentals) | City-supported housing returning to market. Public guidance and directory. | Individual developments have different processes. A directory entry alone does not establish a vacancy. |
| [HPD Mitchell-Lama](https://www.nyc.gov/site/hpd/services-and-information/mitchell-lama-program.page) | City-supervised rentals and co-ops. Public information. New lotteries use Housing Connect. | The program page says the old Mitchell-Lama Connect portal was retired. A waiting-list opening offers a chance to join a queue. Check each development's rules and costs separately. |
| [HPD voucher search guide](https://www.nyc.gov/site/hpd/services-and-information/section-8-housing-search-resources.page) | Public NYC guidance on payment standards, utilities and searching with rental assistance. | Check the issuing agency's current rules. For broker fees use the [current city guidance](tenant-resources.md#before-paying). |

## Market context

- **User export** · [StreetEasy Data Dashboard](https://streeteasy.com/blog/data-dashboard/) offers monthly historical reports by borough or neighborhood. Compare similar unit sizes and periods. The public page offers downloads. Under the [group terms](https://www.zillow.com/corporate/terms-of-use/), do not assume automated retrieval or redistribution rights for these reports.
- **Ingestion by published file, conditional by API** · [HUD Fair Market Rents](https://www.huduser.gov/portal/datasets/fmr.html) are annual area-level gross rent benchmarks by bedroom size. Pick the fiscal year and correct geography for NYC. Public schedules and spreadsheets are listed. The [API](https://www.huduser.gov/portal/dataset/fmr-api.html) needs an account, dataset registration and token. Follow the [usage limits and notice guidance](https://www.huduser.gov/portal/dataset/api-terms-of-service.html). API price and quota were not established. A benchmark cannot confirm the asking rent or voucher approval for a specific unit.

## Comparing two offers

1. Check whether both ads describe the same unit, dates and lease length. A repost or a syndicated copy is weak evidence of a new vacancy.
2. Compare base rent, mandatory recurring charges, variable utilities, one-time costs and refundable amounts separately. [StreetEasy's monthly total](https://support.streeteasy.com/hc/en-us/articles/51204531268116-What-does-total-monthly-price-mean-on-a-rental-listing) includes confirmed fixed required monthly charges when the badge is present. Avoid adding those twice.
3. Compare the actual payment schedule with the [concession-adjusted average](https://streeteasy.com/blog/net-effective-rent-what-does-it-mean-nyc-actual-rent/). If the lease term, conditions or fees are missing, leave them unknown. Recheck availability before relying on an offer.
