---
name: apartment-shortlist
description: Merge rental observations into a traceable shortlist. Use to reconcile duplicate units, refresh prices, preserve passes and explain fit, check or miss decisions.
---

# Maintain the shortlist

Use approved private inputs only. Return changes to the renter for review if no private write was requested. External contact and data sharing each require separate explicit authorization. Keep publication, delivery and form submission outside this workflow.

1. Match by city, established building or tower ID and confirmed unit. Normalize cosmetic labels for comparison and preserve the source spelling. Verify leading zeros and suffixes locally. Hold uncertain aliases apart. A missing unit, price match or shared street address is insufficient to merge.
2. Preserve stable IDs, every observation, price history, first sighting, saves, passes, exclusions and notes. Make replaying the same observation harmless. Tie each populated claimable field to the observation supporting that exact value. Record competing evidence, flag unresolved disputes and avoid inventing values.
3. Keep gross, effective rent, mandatory monthly charges and one-time costs distinct. Confirm terms, eligibility and whether fees are already included. Compare like bases. A net-only quote leaves a gross cap unverified. When an offer changes, recheck its concession and fees before carrying either forward. Distinguish unknown fees from a confirmed zero.
4. Update availability only from qualifying evidence. For a unit previously seen on the same complete inventory, the first qualifying absence gives `unconfirmed` and a second distinct qualifying absence gives `gone`. Failed, blocked, partial or empty reads supply no miss. Preserve history on reappearance. Flag stale evidence and show the last positive time.
5. Test each hard rule as true, false or unknown, including each required commute. “Laundry in building” alone leaves in-unit laundry unknown. “Shared only” fails that requirement. Any false gives `miss`, otherwise any unknown gives `check`, otherwise `fit`. A preference score cannot erase a veto. A pass changes interest only. An explicit exclusion fails a gate. Keep both out of recommendations and retain them in the record.

## Return the changes

Check `budget.over_limit` before deciding the verdict. With `flag` or no selection, show known excess rent or qualification amounts in `over_limits` and keep the home eligible on price. With `rule_out`, a known excess fails the corresponding gate. An unknown amount remains an open question in either case.

With the project files, read `city.json`, `preferences.json`, `sources.json`, `source-records.json`, available `commutes.json` and prior listings and decisions. Output the `listings.json` array and `shortlist.json` object. Apply the shared monthly cost and ranking rules. A net budget falls back to gross if net is missing. Call out any omitted unknown fees. Verify `field_sources` against claims, gate verdicts and score sums. Rank by fit, check, miss, then decreasing score and stable ID. Preserve history and recompute affected outputs.

Compare offer dates across the merged fields. A net rent, discount or fee goes with the rent it was quoted with. Once that rent changes, treat the old terms as unverified, say what they were and withhold a new total until confirmed. The project's merge does this, so ask about the terms its warnings name. Lease length and floor area rule a home out only when the renter marked them `must`, and only on one current, undisputed number that a source stated. Ranges, estimates and old readings stay open questions.

With pasted descriptions only, return one row per candidate with cost basis, evidence date, hard tests, verdict, changes, coverage and next question. Without scoring rules, keep it unscored.

**Example input** — “P 4B and P #04B are verified aliases. Q 4B was passed. P is $2,400 gross plus $35 per month, $2,200 net. Gross cap with fees $2,500. Laundry required, unknown.”

**Example output** — P 4B appears once at $2,435 on the selected basis. Budget passes. Laundry leaves the verdict at `check`. Q remains passed. No price drop is established.
