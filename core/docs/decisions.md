# How it decides

## A failed check is not a missing home

| What happened | Listings | Source health |
| --- | --- | --- |
| Refused, timed out, missing key, unreadable answer or a crash in the adapter | Exactly as before | Failure counted, `last_ok_at` kept |
| Read, but empty | As before | OK |
| Read, but partial: the source or the read is not complete, or a row could not be read | What it lists is updated. What it lacks means nothing. | OK |
| Full read without a home it used to list, first time | `unconfirmed` | OK |
| The same, second time in a row | `gone` | OK |
| Full read of the building without a home it never listed | `unconfirmed`, no miss counted | OK |

Reads can be imported in any order. What each source said, and when, decides what is shown.

Two full reads closer together than half the source's interval (30 minutes when it has none) count as one, and so does the same read merged twice. A home listed again resets the count. A read with a record that had to be left out counts as partial. Exported files are never complete, so an export cannot make a home disappear.

A feed cannot bring back a home that the building's own site has taken down. Replaying a feed read also leaves a later warning from the building intact. A home marked rented or in contract that shows up again without a stated status becomes a question.

## Whose word is shown

The building's own source wins, then the newest statement. Every statement stays in `observations`, and current disagreements go in `conflicts`. Rent quoted before and after required fees counts as one rent. Terms go with the rent they were quoted with.

| What happened | Net rent, concession and fees |
| --- | --- |
| The source that named them, or the one whose rent is shown, names a different rent | No longer shown. The home says what they were and that they need asking about. |
| The rent later returns to the old figure without repeating them | Still not shown |
| They are stated again with the new rent | Shown |
| The next read gives the same rent and does not mention them | Kept, because silence ends nothing |
| Two sources simply quote different rents | The other source's offer is not shown. A fee is, since it is charged whichever rent is right. |

The old statements stay in `observations`, and `lapsed_terms` lists them. In the budget gate, an earlier fee that would push the home over the limit, or an earlier offer on a home that is over it, is an open question.

Units match when only their spelling differs. A new record without a unit number needs the same source's listing key to join a numbered home. Addresses match on the street line, and neither the town nor the postal code may contradict. When unsure, core keeps two entries: "Brooklyn, NY" and "New York, NY" are not joined.

Nothing is worked out from a unit number: the floor stays null unless a source states it.

## Replaying earlier reads

A home can gain a listing key and then a unit number. Its earlier unnumbered reads still belong to it, even without a key. Within the same building, core checks the source, claims, link, note, key and method against the saved history. It looks first for the same timestamp, preferring a matching observation ID. A matching run of repeated reads that strictly spans the timestamp can also recover it. If several homes span it, a unique matching ID or enough identical rows for all of them can resolve the match. Otherwise core leaves the row out with a note.

New runs keep every read time. Older runs kept at most 100 earlier times. A replay can fill a gap, but a late correction that splits the run cannot recover missing evidence on its own. An offer or fee can lapse as a result. If a correction lands at a discarded timestamp, replaying the original row afterward can look like another correction and revive a stale offer or fee. Check the original records before relying on those terms.

## Unknown

A blank cell means nobody said. A cell that cannot be read with one meaning ("yes" for laundry, "no balcony", a weekly price, a date without a year) is reported and left out. The source's words are kept in `feature_details` where they say more than the value.

In the shortlist, an unknown makes a gate null and scores halfway. It never rules a home out. A person who compares net rents sees the listed rent used when no net rent is stated; if a concession is mentioned without its amount, being over the limit stays a question. Unknown required fees do not make the budget gate null, following `rules.monthly_cost`, but the note says they are missing and drafts ask about them.

## Over the rent limit

`budget.over_limit` decides what happens to a home above `hard_max` or `qualify_max`. With `flag`, which is also what a missing value means, the home keeps the verdict its other gates give it and carries the limit under `over_limits`. With `rule_out`, the gate is false and the home is a miss. Either way it scores lower, and a rent nobody stated is still a question.

## Firm lease length and size

Both only move the score unless the person marks them `must` and gives a number. A firm criterion then gives a yes or a no only from one number that all of this is true of:

| Needed | Otherwise the home stays a question that says |
| --- | --- |
| A source stated it | not stated, or worked out and not stated |
| It is one number | the source's own words, such as "12 to 18 months" or "about 650" |
| No other source says something different, however old | who said what, and when |
| It was seen in the last 7 days | how long ago |
| For a lease, it was quoted with the rent now shown, not an earlier one or another source's | that it went with a different rent |

`stated(listing, path, now)` makes this check and names the source. The same rule applies to a yes, so an old number cannot confirm a home either. A number exactly on the limit is accepted. Drafts ask about a firm criterion that is still open, before anything less important.

A single stated lease length is taken at its word: a home listed with a 12 month lease is ruled out for someone who needs at least 18, although the landlord might agree to more.

## Your own answer

A person can settle a lease length or a size that sources leave open. The answer is a `resolution` document beside the listing. It applies to that field of that home, never changes an observation, and is marked `answered_by: "you"` wherever it decides something. It needs one number, the day it was learned and how it is known: asked, in writing or seen. A range, an estimate or a guess is refused, and the question stays open.

| What happens next | The answer |
| --- | --- |
| Sources repeat what they were saying when it was settled, say nothing, or come round to it | Still holds |
| A source says something it was not saying then, and it is not this answer | Open again |
| The source changes back afterwards, or agrees for a while and then goes back | Open |
| A file read later holds a different claim dated on or after the day the answer was learned, and newer than what was known from that source | Open again |
| The same, dated earlier, or since replaced by that source's own later word | Still holds |
| For a lease, the rent it went with changes, or 30 days pass | Open again |
| The person removes it | Gone, and the sources decide as they did before |

An answer that is open again leaves the field a question, even when every source now agrees with the others, because they do not agree with the person. Settling it anew or removing it ends that. It moves the score only while it holds. Drafts stop asking about a settled fact and ask again once it is open, and never mention the answer.

## Freshness

A home known only from exported files is provisional, whatever the file says about its status. `provisional(listing, now)` says how old the file is. It stops applying once the person types in what they saw or a source that can be read lists the home. Provisional does not change the verdict; the app shows the two together.


`last_checked_at` moves on every successful check, even one that misses the home. Freshness therefore uses the newest observation. After 7 days without anyone seeing a home, its availability becomes a question. An export needs a date from its rows or from the person, and is never assumed to be from today.

A row in an export does not prove a home is available, so it starts as `unconfirmed` unless the file has a status column.

## Commutes

This module never works out a route. Minutes come from a provider or from trips the person looked up.

- The slowest time stays null unless every leg and wait has one, or the person says what a slow day adds. `worst_basis` records which.
- `rules.option_ok` judges each trip on the last day of the move-in window. An unknown slowest time cannot pass a slowest-time limit.
- A "no" also needs every accepted way to have been measured. One slow bus says nothing about bike share. The missing ways are named in the note. Public transit counts as one way, because routers and map apps compare all lines at once. A mixed trip does not stand for either of its parts, and a closed line does not stand for the others.
- The one shortcut is distance. If the straight line at top speed (7 km/h on foot, 30 by bike, 35 by e-bike, bike share or scooter) already takes longer than the limit, that way is ruled out. This is never shown as a travel time.
- A place with no time limit accepts any trip, and the note says that no limit was set.
- Closures apply from their first day until a stated end. Delays make the answer unknown.

Trips the person looked up are stored with their day, in an option whose id starts with `mine-`. The same way looked up again replaces the older look. Trips from a provider are never changed or removed. After 60 days a look is marked old, which is a reminder and does not change the answer.

## Score

Each weight becomes a share of 100 points. Cost falls from full marks at the comfortable amount to 40% at the limit. A commute falls from full marks at a third of the limit to half at the limit. An unconfirmed home loses 10 points. Every part carries a note. Rank order is the contract's: verdict, score, id.

## Drafts

Off until `contact.drafts_enabled` is true. A draft states only what a source published, with each fact listed in `facts_used`, and asks up to five open questions, firm wants first. It adds the signature and nothing else about the household: no budget, dates, workplace, commute, other names or notes. Visit times appear only when the person gives them.

There is no code that sends. `mark_sent` records what the person says they did and sets the follow-up day. No follow-up is suggested for a home that is gone, declined or already followed up.
