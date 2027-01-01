# Which home still works if you miss your ride?

[Concept film (MP4, 36 seconds)](concept.mp4) · [Back to the project](../../README.md)

This is the text alternative to a silent animation. The city, buildings, prices, travel times and renter are fictional. The illustrations show a proposed workflow. They are independent of the sample data in the repository.

## 0:00–0:05.5 · Two homes, one destination

The camera moves over a riverfront district. A gold **A** marks a building across the water from a studio. A mint **B** marks another on the studio side of the river. A flag marks the studio.

> Which home still works if you miss your ride?

## 0:05.5–0:11.5 · Where the prices came from

Two buildings appear side by side. A building availability page lists A at **$1,720 per month**. A manual listing check gives **$1,840 per month** for B. Neither price settles the question of required fees. An unknown fee stays unknown.

## 0:11.5–0:17 · The renter’s limits

> Even if I miss a ride, I need to get there in 40 minutes.

The renter sets a monthly limit of **$1,900 including fees**, a typical trip limit of **30 minutes** and a limit of **40 minutes after one missed departure**. Both travel limits apply door to door.

## 0:17–0:23 · A typical morning

Two routes trace across the [illustrated city](two-routes.svg). A dotted stretch marks the ferry crossing from A. A solid line follows the tram route from B. The ferry trip is six minutes faster. Both totals include walking and waiting.

## 0:23–0:29 · One missed departure

![The ferry trip crosses the 40-minute limit after a missed departure. The tram trip stays below it.](commute-comparison.svg)

The bars grow by the time spent waiting for the next departure. This example tests one specific delay. Longer disruptions are possible.

| Trip | Typical | Extra wait | Total | Against the limit |
| --- | ---: | ---: | ---: | --- |
| A by ferry | 22 min | 26 min | 48 min | 8 min over |
| B by tram | 28 min | 8 min | 36 min | 4 min under |

## 0:29–0:36 · A question before a visit

The view closes in on B. It makes the shortlist with **$60 left for required monthly fees**. The renter still needs to confirm both cost and availability. An optional draft appears, marked **unsent**.

> Could you confirm all required monthly fees and whether the apartment is still available?

Saving the home contacts nobody. The renter decides whether to ask for a draft and whether to send it.

## Reproduce the commute comparison

You can check the film’s numbers with the repository’s [trip builder](../../core/commute.py) and [decision rules](../../aptsearch/rules.py). Each fictional journey includes two three-minute walks and a two-minute wait. A missed departure adds another 26 minutes for the ferry or eight for the tram. No routing service or timetable is involved.

From the repository root, run this in a POSIX shell with Python 3.11 or newer.

```sh
python3 -B - <<'PY'
from core.commute import make_option
from aptsearch.rules import option_ok

limits = {
    "allowed_modes": ["walk", "ferry", "tram"],
    "allow_mixed": True,
    "max_typical_minutes": 30,
    "max_worst_case_minutes": 40,
    "max_transfers": 0,
    "max_walk_minutes": None,
}

for mode, ride, extra in [("ferry", 14, 26), ("tram", 20, 8)]:
    trip = make_option(
        [{"mode": "walk", "minutes": 3},
         {"mode": mode, "minutes": ride},
         {"mode": "walk", "minutes": 3}],
        evidence="estimated",
        waits=2,
        slow_day={"basis": "missed_connection", "extra": extra},
    )
    times = trip["door_to_door"]
    print(mode, times["typical"], times["worst"], option_ok(trip, limits, "2030-05-06"))
PY
```

The columns show the mode, typical minutes, minutes after a missed departure and whether the trip meets the limits.

```text
ferry 22 48 False
tram 28 36 True
```

Try lowering `max_worst_case_minutes` to 35. Both trips now miss the limit, even though both typical journeys still take less than 30 minutes.
