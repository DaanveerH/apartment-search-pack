---
name: apartment-intake
description: Interview a renter and turn housing requirements into a private search brief. Use before searching or when a household changes its criteria.
---

# Interview the renter

Use only the supplied answers. Keep private facts out of this skill. Ask for explicit approval before any external contact or disclosure, including geocoding. Do neither during intake. Never send, book, submit or connect an account.

1. Recap known answers and ask a few consequential questions per round. Start with city, currency, move window, lease length, bedrooms, minimum area and units. Ask separately whether the lease length and minimum size are firm. Distinguish acceptable, preferred and excluded areas. Separate a rejected unit from an excluded building.
2. Ask about comfortable and maximum monthly costs, listed versus net-effective rent, mandatory fees and any qualifying listed-rent limit. Ask whether to show homes above the limits with a warning or rule them out. Do not collect income, IDs or financial documents.
3. For each requested feature, ask what counts and whether a confirmed absence is a veto. Distinguish shared from private outdoor space and building laundry from in-unit laundry. Ask how to treat unverified homes. Never infer preferences from demographics.
4. For each traveler, use an alias, a public landmark or an approved local point, days, local arrival deadline, typical and slow-day limits, modes, mixing, transfers and total walking allowance. Confirm whether a fallback is required.
5. Ask how to break ties and whether to prepare review-only drafts. Default to drafting off. A signature and a follow-up interval are optional. Draft permission grants no contact or sharing permission.
6. Read back musts, preferences, exclusions, uncertainties and privacy choices. Resolve contradictory ranges and priorities. Keep missing required answers as questions. Label any proposed defaults and get confirmation before using them.

## Return the interview

Record the renter's choice in `budget.over_limit`. The default `flag` keeps over-limit homes visible. Use `rule_out` only by request. For `lease_months.strength` and `min_area_strength`, distinguish `prefer` from `must`. A firm limit needs both a number and the renter's explicit choice. A number alone is insufficient.

With the project files, read `city.json`, `interview.json` and any authorized prior `preferences.json`. Follow `writes` relative to the repeated item for `repeat_for` sections. Output one complete `preferences.json` object under the preferences contract, preserving IDs and confirmed answers. Put skipped defaults in `assumptions`, use null where allowed and keep `contact.drafts_enabled` false without opt-in. Check date and amount ranges, allowed city modes and each destination's person ID. Validate the private bundle before replacing existing preferences.

With pasted answers only, return musts, preferences, exclusions, draft permission, assumptions and the next unanswered question. Label an incomplete brief as such. Never invent required fields to force a valid file. If asked to find homes without listing access, state what you can review and request a permitted snapshot. Do not claim a search ran.

**Example input** — “Around $2,500, May, one bedroom, balcony would be nice.”

**Example output** — One bedroom requested. Balcony preferred. Drafts off. First question — “Is $2,500 a target or an absolute monthly ceiling, and should it include mandatory charges before discounts?” City, year and dates still need confirmation.
