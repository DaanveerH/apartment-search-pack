"""Decisions more than one part of the system makes, kept in one place so they cannot drift apart.

Answers are True, False or None. None means not known, and callers must show it as an open question.
"""


def monthly_cost(listing, budget):
    """What the home costs a month on the person's chosen basis, or None when that rent was not published."""
    rent = listing["rent"]
    base = rent["gross"]
    if budget["basis"] == "net_effective" and rent["net_effective"] is not None:
        base = rent["net_effective"]
    if base is None:
        return None
    return base + ((rent["required_fees"] or 0) if budget["include_required_fees"] else 0)


def rules_out(budget):
    """Whether a home above the rent limits is ruled out. Unless the person chose that, it is only marked."""
    return budget.get("over_limit", "flag") == "rule_out"


def firm(preferences):
    """The criteria that may rule a home out only because the person said so: "lease" and "size". Without that they only move the score."""
    lease, area = preferences["lease_months"], preferences["min_area"]
    out = {"lease"} if lease.get("strength") == "must" and (lease["min"] is not None or lease["max"] is not None) else set()
    return out | ({"size"} if preferences.get("min_area_strength") == "must" and area else set())


def within(value, limit):
    return True if limit is None else None if value is None else value <= limit


def both(answers):
    """False if any is False, else None if any is None, else True."""
    answers = list(answers)
    return False if False in answers else None if None in answers else True


def in_effect(disruption, day):
    """Dates are ISO strings. With no end date known it stays in effect."""
    return disruption["from"] <= day and (disruption["until"] is None or day < disruption["until"])


def option_ok(option, destination, day):
    """Is this way of travelling acceptable on this day? Unknown slowest times and delays answer None."""
    modes = {g["mode"] for g in option["legs"]}
    ridden = modes - {"walk"}
    if not (ridden or modes) <= set(destination["allowed_modes"]):
        return False
    if len(ridden) > 1 and not destination["allow_mixed"]:
        return False
    time, live = option["door_to_door"], [d for d in option["disruptions"] if in_effect(d, day)]
    return both([
        within(time["typical"], destination["max_typical_minutes"]),
        within(time["worst"], destination["max_worst_case_minutes"]),
        within(option["transfers"], destination["max_transfers"]),
        within(option["walk_minutes"], destination["max_walk_minutes"]) if ridden else True,
        False if any(d["effect"] == "closed" for d in live) else None if live else True,
    ])


def best_option(commute, destination, day):
    """(answer, option). Prefers accepted trips, then open questions, then the quickest typical time.

    With no commute document, or one that found nothing, the answer is None: not measured is not a refusal.
    """
    order = {True: 0, None: 1, False: 2}
    judged = [(option_ok(o, destination, day), o) for o in (commute or {}).get("options", [])]
    if not judged:
        return None, None

    def key(pair):
        time = pair[1]["door_to_door"]
        return order[pair[0]], time["typical"], time["worst"] if time["worst"] is not None else float("inf"), pair[1]["id"]
    return min(judged, key=key)


def emphasis(entries, selected=False):
    """How the map draws a building, from the shortlist entries of the homes in it."""
    if selected:
        return "focus"
    if any(e["interest"] in ("interested", "favorite", "visiting") for e in entries):
        return "interested"
    if any(e["interest"] != "passed" and e["verdict"] != "miss" for e in entries):
        return "candidate"
    return "muted"
