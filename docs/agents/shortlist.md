# Maintain a shortlist that explains itself

[Workflow](index.md) · [Reusable skill](../../skills/apartment-shortlist/SKILL.md) · [Compare commutes](commutes.md)

Use the [city](examples/city.json), [confirmed preferences](examples/preferences.json), [source register](examples/sources.json), [new observations](examples/source-records.json) and any previous private listings, decisions and trips. Return a proposed change set before updating an existing private search. Keep the renter's notes and exclusions out of published source material. Never transmit the shortlist or contact a publisher without explicit authorization.

## Resolve identity before price

1. Confirm the city, building and tower. Use the existing building ID or a verified address match. Normalize cosmetic unit prefixes, case and spacing for comparison. Check significant zeros, suffixes and tower letters against evidence. Retain the original label in the observation note.
2. Match a known unit within its building. If the unit is missing, a stable publisher key can tie a repeat read to that publisher's entry. Hold weak matches apart for review. A shared floor plan, photo, rent or building link cannot identify a unit.
3. Keep a stable listing ID. Preserve first sighting, prior observations, history, interest, passes, exclusions and user notes. Replaying the same evidence should produce no duplicate home, price event or alert.
4. Resolve each field separately. Prefer current, authoritative unit evidence, using recency to break ties of comparable reliability. A transcription can be mistaken. Preserve competing claims in `observations`, record live disagreements in `conflicts` with both IDs, and flag which facts need rechecking. Never average disputed prices.

For each populated claimable field in the [listing contract](../../contracts/listing.schema.json), `field_sources` must point to an observation with the same field and value. Leave an unknown listing value null and omit its source mapping. If a computed value is needed, preserve inputs and add a separate `derived` observation with a null source ID, method, input IDs and calculation in its note. Do not put a derived record into an adapter response.

## Reconcile the two quotes

The [two records](examples/source-records.json) identify Pavilion 4B. The export explicitly confirms #04B as an alias. Q 4B, which the renter passed on, is a different home.

| Question | Evidence and arithmetic | Result |
| --- | --- | --- |
| What is due in a normal paid month? | `o-desk` lists $2,400 gross and $35 mandatory per household | **$2,435** |
| What is the advertised net rent? | `o-export` lists $2,200. The unit sheet's terms give $2,400 × 11 ÷ 12 | **$2,200** before fees |
| What is the average including fees? | The $35 charge applies in all 12 months | **$2,235** |
| Did the rent fall? | Gross and net describe the same offer on different bases | No comparable change |
| Is laundry in the unit? | “Laundry facilities” gives no location. “Shared only” would rule it out. | Unknown |

Use [the shared cost rule](../../aptsearch/rules.py) when available. Gross requires a known listed amount. A net-effective budget uses advertised net when known and otherwise falls back to gross. Label the fallback. Add required household monthly fees once if requested. When fees are unknown, disclose the omission in the budget gate and call the result an incomplete estimate. Do not overwrite unknown fees with zero. Keep one-time charges and refundable deposits separate.

For a per-person fee, confirm who is charged, retain the source wording in `rent.fees_note` and derive the household total. Never assume the number of travelers equals the number of leaseholders. Recheck concessions, lease term and eligibility after a gross change. A new gross quote alone cannot renew an expired offer.

## Refresh without losing the renter's decisions

This separate exercise assumes a previously positive **complete** building inventory and distinct, sufficiently spaced checks. The bundled unit sheet and export are partial. They cannot establish absence.

| Input in order | Output for Pavilion 4B |
| --- | --- |
| Unit listed, renter marks favorite | `active`, zero misses |
| Complete nonempty read omits 4B | `unconfirmed`, one miss. Show the earlier positive evidence. |
| Check blocked, then an empty or truncated response | Still one miss. Log failed attempts separately. |
| Next qualifying complete inventory omits 4B | `gone`, two misses. Keep the record and favorite. |
| Same source explicitly lists the same unit again at $2,460 gross | `active`, zero misses. Record a return and the $60 gross change. Recheck fees and discounts. |

A missing row cannot prove a lease was signed. Reserve `rented` or `in_contract` for explicit evidence. An older export cannot overturn newer availability. Use the [project rules](../architecture.md#rules-shared-by-several-parts) for applicable checks and retain the last positive time even when a complete absence moves the check time forward.

**Watch for old offer terms.** The [merger](../../core/listings.py) stops showing a net rent, free month or fee once the rent it was quoted with changes, and says what it was. In this return scenario report “$2,460 listed, current fees and incentive unverified.” Do not quote a new all-in price or call the incentive current until the new offer supports it.

## Rank and explain

Evaluate firm limits first. Check availability, move window, bedroom count, geography, explicit exclusions and each required feature or trip. Apply the renter's choice for rent and qualification limits. Show one reason per gate. Any false produces `miss`. Otherwise an unknown produces `check`. All true produces `fit`. Keep unresolved conflicts visible even when one displayed value passes. Preferred features can move the score within a verdict. They cannot override a veto.

**Flag or rule out.** Suppose the renter changes the comfortable amount to $2,100 and the monthly limit to $2,200. Pavilion 4B is $235 over. If `budget.over_limit` is omitted or set to `flag`, put the warning in `over_limits`. The verdict stays `check` because laundry is still unknown. If the renter chooses `rule_out`, the budget gate fails and the verdict becomes `miss`. Apply the same choice to the qualification limit. An unknown rent remains an open question.

**Firm lease length and size.** The `area` gate refers to geography. The `lease` and `size` gates exist only when the renter chose `must` for `lease_months.strength` or `min_area_strength` and gave a number. Never set either for them or suggest a threshold. A gate is false only for one current number that a source stated and nobody disputes. A range, an estimate, an old reading or two different numbers leave it open. Keep the source's words in `rent.lease_note` or `size.area_note`, and ask.

**The renter's own answer.** When the renter has asked or checked, record it as a [resolution](../../contracts/resolution.schema.json) with the day and how they know. Never write one from your own reading of the sources, and never turn “I think so” into one. Leave the observations as they are.

Return [merged listings](examples/listings.json) and a [shortlist](examples/shortlist.json) sorted by verdict, descending score and stable ID, with consecutive ranks and newest changes first. [The shortlist contract](../../contracts/shortlist.schema.json) keeps `interest` separate from `verdict`. A pass alone records interest. An explicit exclusion also fails a gate. Do not recommend a passed home because a price update improved its score.

**Worked output** — Pavilion 4B is a favorite with verdict `check`. It is $65 below the ceiling, $135 above comfort, and both travelers have an acceptable option. In-unit laundry is unresolved. With the household's weights, the [project ranker](../../core/shortlist.py) gives 23.8 of 40 for cost, 24 of 40 for travel and 5 of 20 for features. The sum rounds to **53 of 100**. The laundry gate stays open regardless of points. If the ranker is unavailable, return the gates and evidence without inventing a score.

After a change, recompute affected gates and the comparison, revise map labels and flag any drafts relying on superseded evidence. Building-level [public record checks](../../contracts/building-check.schema.json) belong beside the shortlist, outside its score. A missing record establishes no safety conclusion.
