# Compare the whole trip

[Workflow](index.md) · [Reusable skill](../../skills/apartment-commute/SKILL.md) · [Map handoff](map-handoff.md)

Start with the [city](examples/city.json), [destinations](examples/preferences.json) and [building](examples/listings.json). Use supplied routes, permitted local data or a lookup the renter has already made. A query can disclose both a likely home and a routine. Before using an external service, show the provider, purpose and exact proposed endpoints and obtain explicit authorization. Public stops and local matching often suffice. Never send a full private shortlist.

## Build comparable options

1. Confirm the day, city time zone, arrival deadline and direction. Use the project's evaluation day (`move_in.latest` or the search date if absent). Identify the actual timetable day separately and disclose mismatches, holidays or expired data. For overnight service, check the agency's [GTFS service day](https://gtfs.org/documentation/schedule/reference/#term-definitions). Clock times can extend beyond midnight in a feed.
2. Start and end at the approved points. Walk along usable streets and crossings. For a station, include entrance time, platform access, waits, transfers, boarding cutoffs and the final walk. Do not count a wait again if the itinerary already includes it.
3. For bike share, include both dock walks, unlocking, riding and returning the bike. Ask whether private cycling, e-bikes and shared bikes are interchangeable. An available dock now cannot establish future availability. Include parking or pickup waits where relevant to other modes.
4. Record the weakest evidence used in the total as measured, scheduled or estimated. Include provider, data date, calculation time, service date, arrival target and known disruptions. Explain slow-day evidence, such as the next departure after a miss. Leave an unsupported worst time null with `worst_basis=unknown`.
5. Check arrival, each person's limits and allowed modes. A walk to a bus counts toward total access walking. Two different ridden modes need mixed-mode approval. Respect closures from their start through the day before reopening. An unknown end keeps the disruption in effect. A delay with unknown impact leaves timing open.

## Two travelers on Tuesday, May 7, 2030

The [fictional comparison](examples/commutes.json) uses UTC. A needs public stop A by 09:00, at most 35 minutes typically and 45 on a slow day. B needs public stop B by 08:45 in at most 40 minutes, with no separate slow-day cap. Each allows one transfer and 15 minutes on foot within a ride.

| Traveler and option | Door-to-door minutes | Example leave → arrive | Slow day | Decision |
| --- | --- | --- | --- | --- |
| A, bus A1 | 6 walk + 4 wait + 16 ride + 5 walk = **31** | 08:25 → 08:56 | 43 with a missed bus | Passes duration caps |
| A, bike share | 4 walk + 1 unlock + 15 ride + 1 return + 4 walk = **25** | 08:30 → 08:55 | Unknown | Faster, dock risk unresolved |
| A, walk | **49** | 08:10 → 08:59 | Unknown | Exceeds typical cap |
| B, ferry B2 | 8 walk + 7 wait + 13 ride + 6 walk = **34** | 08:05 → 08:39 | 54 with a missed sailing | Works on schedule |
| B, bus B3 | 7 walk + 5 wait + 27 ride + 5 walk = **44** | 07:58 → 08:42 | Unknown | Arrives in time, exceeds duration cap |

**Recommendation** — Use A1 as A's verified choice under the supplied assumptions. Bike share could save six minutes if dock risk is acceptable. B2 is B's only qualifying option. A missed A1 would arrive at 09:08, and a missed B2 at 08:59. Both would be late even though A's slower trip remains under the 45-minute duration cap. If punctuality after a miss is mandatory, verify earlier departures before calling either reliable.

**Stress test** — Close the ferry on May 7. The bus is four minutes over B's limit, so the supplied routes fail that required trip. A home that needed only a laundry check now misses a hard requirement in this scenario. Preserve the original comparison and label the counterfactual. Do not silently relax B's limit or average the two trips.

Subtracting 34 minutes from 08:45 gives 08:11. That is an arithmetic limit. It does not replace the example's 08:05 departure with time to catch the 08:20 sailing.

## Add trips the renter looked up

The [starter](../../starter/README.md#4-add-trips) accepts one trip at a time on its page, or a CSV file with one way to a row. Offer to write that file from what the renter tells you:

```csv
building,destination,legs,waits,slowest,slowest basis,evidence,looked up on
1 Pier Street,Clinic,walk 4 > ferry Harbor Line 14 > walk 3,5,41,missed connection,scheduled,2030-01-08
1 Pier Street,Clinic,bikeshare 24,,,,estimated,2030-01-08
```

Put the minutes last in each part. Leave `slowest` empty when nobody knows it. `slowest basis` is `observed range`, `missed connection`, `frequency` or `assumed buffer`. Never fill in minutes that the renter or an approved source did not give.

## Return the comparison

Produce one [commute document](../../contracts/commute.schema.json) per building and destination in `commutes.json`. Keep distinct route options, ordered legs and known paths. The total can exceed the moving legs by waits and handling time. A missing document means unmeasured. An empty options array means a search found none. Report coverage and missing modes before concluding that no acceptable trip exists.

When available use [the project commute judge](../../core/commute.py) to check mode coverage as well as [the shared option rules](../../aptsearch/rules.py). A slow bus does not settle whether an unmeasured bike trip would work. Report a recommended qualifying option, faster unresolved alternatives and the no-service fallback. Return trips require their own evidence and a separate note because this contract models travel to a destination. Use an explicitly labeled manual comparison for any unimplemented routing feature.
