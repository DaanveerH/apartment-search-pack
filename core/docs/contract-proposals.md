# Proposed contract changes

Nothing in `contracts/` was edited. Core works with version 1.0 as it stands; each row says how. Rows 1, 2, 4 and 5 could be added within 1.0. The rest are changes to shared code or to wording.

| # | Proposal | Why | Until then |
| --- | --- | --- | --- |
| 1 | Add `ebike` to the travel modes | People accept e-bikes and regular bikes separately, and the times differ | A trip leg is `bike` with line `e-bike`. The preference is `bike` plus an assumption, `destinations.<id>.allowed_modes.ebike` or `.ebike_only`. **Do not delete that assumption when the person confirms it**, or the choice is lost. Core switches to `ebike` by itself once the mode exists; saved documents would need converting. |
| 2 | Add `ways_tried` to `commute`, a list of modes | "No trip found" and "never looked" are different answers | A way counts as tried only when a trip using it alone is present |
| 3 | Make `rules.best_option` aware of 2 | On its own it answers "no" when the only trip measured is one the person would not take, such as a long walk when the subway was never checked | `core.judge` adds the check. Other callers should use `core.judge`. |
| 4 | New `source-check` contract | Failed checks need a home of their own, away from listings. The app also has to show them. | A plain dict, described in the README |
| 5 | Shortlist gates `size` and `lease` | `min_area` and `lease_months` are in the preferences, but no gate could hold them | Done. They apply only when the person marks them `must` |
| 6 | Pass `preferences` to `SceneBuilder.build` | Destinations and the best route both depend on them | Given to `Scenes(preferences)` |
| 7 | Let `CommuteProvider.compare` return None | It is typed to return a commute, yet a missing document means "not measured" | `LookedUpTrips` returns None |
| 8 | Judge trips from `move_in.earliest` when no latest date is given | architecture.md says to use the search date then, so a closure that ends before the move still counts | Follows architecture.md. The answer is at worst an open question, because a closed trip no longer rules a home out. |
| 9 | Decide whether unknown required fees should leave the budget gate null | "Unknown is never treated as yes" and `rules.monthly_cost` point in different directions for a home just under the limit | Follows the shared rule and says so in the note |
