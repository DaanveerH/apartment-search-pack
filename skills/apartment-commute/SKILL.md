---
name: apartment-commute
description: Compare door-to-door travel from rental candidates to multiple destinations. Use for arrive-by constraints, mixed modes, missed connections and fallback routes.
---

# Compare commutes

Use local or supplied data first. An external route or geocoding query needs explicit authorization for that provider, purpose and exact input. Use aliases or public anchors when exact endpoints are unnecessary. Keep the resulting comparison private. Preparing it never authorizes outbound contact or onward sharing.

1. For each building and destination, confirm the traveler, service date and time zone, arrive-by deadline, allowed modes, mixed-mode policy, transfer and walking caps, typical and worst-case limits, accessibility needs and required backup.
2. Compare realistic alternatives on the same service day. Include access, boarding margin, waiting, transfers, travel and egress once each. If it is unclear whether a quoted wait includes boarding, flag that assumption. Include unlock, return and dock risk for bike share. Check actual pedestrian connections, departure times, disruptions and return service where relevant. A straight line gives no travel time.
3. Label measured, scheduled or estimated evidence by its weakest component. Give provider, data date, computation time and limitations. Name the slow-day basis, such as a missed connection. Unknown worst time stays unknown. Distinguish a calculated departure limit from a timetabled departure.
4. Evaluate each route separately. Walking access differs from combining two ridden modes. Respect every required cap and closure. An unverified required bound stays open. Evaluate a disrupted day separately, then compare travelers side by side. Do not average away a failed trip.

## Return the trips

With the project files, read `city.json`, `preferences.json`, `listings.json` and any current trip evidence. Evaluate disruptions on `move_in.latest` or the search date if absent. Respect the timetable's actual `service_date`. Return a `commutes.json` array under the commute contract, one document per building and destination. Verify references, totals and the link between `worst_basis` and the slowest time. Use actual leg geometry only when available. A missing document means unmeasured. Empty options mean a search found none. Neither alone proves impossibility.

With pasted descriptions only, return a table of options, arithmetic, recommended route, fallback, missing evidence and implications for each home. Separate return-trip notes from the outbound comparison.

**Example input** — “Arrive by 08:45 UTC, 40 minutes maximum. Ferry access 8, wait 7, ride 13, exit 6. All-bus 44.”

**Example output** — Ferry 34 minutes. 08:11 is the latest theoretical start, subject to the sailing. Bus exceeds the cap by 4 minutes. Without the ferry, neither supplied option meets the requirement.
