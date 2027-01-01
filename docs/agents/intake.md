# Interview the household

[Workflow](index.md) · [Reusable skill](../../skills/apartment-intake/SKILL.md) · [Next step — sources](sources.md)

Start with the decision the renter needs to make. If they already supplied a brief, read it back and ask only what could change the search. Keep real answers in the approved private workspace. Use aliases for people, public landmarks for destinations and a redacted summary for review. Never request credentials, identity documents, income statements or an employer name.

## Ask in short rounds

| Round | Ask the renter | Record |
| --- | --- | --- |
| Place and timing | “Which city and areas work? Which are off limits? When could the lease start, and for how long?” | City, currency, time zone, earliest and latest dates, lease range. Separate required areas and exclusions from areas to prefer or avoid. Ask whether a lease length is firm. Only then set `lease_months.strength` to `must`. |
| Cost | “What feels comfortable and what is the highest acceptable monthly payment? Before or after concessions? Include mandatory monthly fees?” | `comfort_max`, `hard_max`, `basis`, `include_required_fees`. Ask whether homes above the limit should be marked (`over_limit: "flag"`, the default) or ruled out (`"rule_out"`). Never choose ruling out for them. If useful, accept a renter-supplied listed-rent qualification cap. Keep one-time cash needs separate. |
| Home | “What is the smallest acceptable layout? Which missing features would make you say no?” | Bedrooms, minimum area in city units and exact feature values. Ask whether the minimum is firm. Only then set `min_area_strength` to `must`. A studio is zero bedrooms. For laundry, clarify in-unit versus anywhere in the building. |
| People and trips | “For each traveler, where can we measure to without a private address? On which days, by what time, and how long on a bad day?” | A separate destination per traveler and purpose. Ask about allowed modes, mixed trips, transfers, total walking on multi-leg trips, accessibility and required backups. |
| Priorities | “Two homes meet every requirement. One costs less, one saves ten minutes. Which should come first?” | Relative weights, preferred buildings, rejected units, reasons if useful, and whether to show homes needing verification. Never infer preferences from demographics. |
| Boundaries | “May I prepare text for you to review? Should I suggest a follow-up date after you tell me you sent it?” | Drafts off until enabled. Optional approved signature and interval. Permission to draft covers only the review copy. |

Ask for functional requirements, such as a step-free entrance, without asking why. Record the difference between needing a specific unit and liking a building. Confirm whether a rejected unit excludes just that apartment or the whole building.

## Resolve ambiguities before filtering

- “About $2,500” is a target until the renter confirms a ceiling. Ask how a free month affects the decision and whether the higher monthly cash payment is sustainable.
- “Near work” needs a destination and a test. Use a supplied public point or ask the renter to pick one privately. Do not send an address to a geocoder, routing site or other assistant without explicit approval for that disclosure.
- A request for “private balcony” is narrower than the contract's `outdoor=private`. Retain the balcony question for manual review. A private patio alone cannot confirm it.
- Show contradictions together. For example, ask which May date to keep if the earliest is after the latest. Avoid silently relaxing a ceiling or resolving a household disagreement by averaging.
- Show proposed defaults in `assumptions` with the affected field. If a required value is still missing, return a partial brief and the next question. Keep the last confirmed preferences intact.

## Worked conversation

**Renter** — “We want one bedroom in Quay in Lumen Bay. About $2,500. We need laundry and would like private outdoor space.”

**Assistant** — “Is $2,500 a hard ceiling including recurring fees before discounts? Which start dates and lease length work? Does shared laundry count?”

**Renter** — “Yes. $2,300 is comfortable and $2,500 is also our listed-rent qualification ceiling. May 6 or 7, 2030 for twelve months. We need our own washer and dryer. Building Q, unit 4B is out.”

**Assistant** — “Where should each Tuesday trip end, what are your limits, and how should I handle an unverified home?”

**Renter** — “A needs public stop A by 09:00 UTC within 35 minutes, 45 on a bad day. Walk, bus or bike share. B needs public stop B by 08:45 within 40 minutes by bus or ferry. No second limit for B. Both trips matter. One transfer and 15 minutes of walking within a ride are fine. No mixing rides. Keep uncertain listings visible.”

**Renter, after the priority and permission questions** — “Give cost and travel equal weight, outdoor space half as much. You can draft for me. No signature. Suggest a follow-up after two days. I send everything.”

**Return for confirmation** — “Quay only. One bedroom, May 6–7, twelve months. $2,500 gross with mandatory monthly charges, separate $2,500 listed-rent limit. In-unit laundry and both trips are required. Private outdoor space helps. Only Q 4B is excluded. Keep unknowns visible. Drafts stay here. No one will be contacted.”

## File handoff

Use the [interview contract](../../contracts/interview.schema.json) and the selected city's [city contract](../../contracts/city.schema.json). The [core interview](../../core/interview.py) adapts the question choices to the city. A [sample interview](../../examples/harbor-city/interview.json) illustrates question routing. Its `writes` paths apply to the repeated item when a section repeats. Supplement missing questions such as unit exclusions and relative weights in conversation. The result is a [preferences document](../../contracts/preferences.schema.json), never an edited question script.

Compare the [fictional city](examples/city.json) and [completed preferences](examples/preferences.json). The accepted weight ratio is 4, 4, 2 for cost, travel and features. Real defaults require confirmation. If the renter changes a constraint, retain stable IDs, update the timestamp, call out changed gates and recompute only affected outputs. Keep outreach and sharing permissions separate from rental preferences.
