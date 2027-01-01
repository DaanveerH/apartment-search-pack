"""The person's own answer when sources disagree or say nothing clear, starting with lease length and floor area.

An answer sits beside the observations and never edits one. It holds for one field of one home until the person removes it or
something new comes in. After that the field is a question again, even if a source now looks clear, because the two do not agree.
"""
import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from aptsearch import contracts

from . import text
from .listings import IN_WORDS, _reads, _same_rent, _when

FIELDS = tuple(IN_WORDS)
BASES = {"asked": "you asked the building or agent", "in_writing": "you have it in writing", "seen": "you checked it yourself"}
GOOD_FOR_DAYS = {"rent.lease_months": 30, "size.area": None}      # terms on offer change; a home does not grow


def _statements(listing, field):
    """[(observation, value, words)] for everything any source said about the field, oldest first."""
    oldest_first = sorted(reversed(listing["observations"]), key=_when)
    return [(o, o["claims"].get(field), o["claims"].get(IN_WORDS[field])) for o in oldest_first if field in o["claims"] or IN_WORDS[field] in o["claims"]]


def latest_statements(listing, field):
    """The latest thing each source said about the field, newest first."""
    latest = {}
    for o, value, words in _statements(listing, field):
        latest[o["source_id"]] = (o, value, words)
    return sorted(latest.values(), key=lambda s: _when(s[0]), reverse=True)


def _rent(listing):
    path = "rent.gross" if listing["rent"]["gross"] is not None else "rent.net_effective"
    amount = contracts.field(listing, path)
    if amount is None:
        return None
    o = next(o for o in listing["observations"] if o["id"] == listing["field_sources"][path])
    return {"field": path, "amount": amount, "source_id": o["source_id"], "observed_at": o["observed_at"]}


def settle(listing, field, said, basis, learned_on, city, now, note=None):
    """A resolution document. ValueError explains an answer that is not one sure number."""
    if field not in FIELDS:
        raise ValueError("Only the lease length and the size can be settled this way")
    if basis not in BASES:
        raise ValueError("Say how you know: you asked, you have it in writing, or you checked it yourself. If you are not sure, leave it open")
    if isinstance(said, bool) or text.blank(said) or isinstance(said, str) and re.search(r"\d\s+\d", said):      # "600 650" is two numbers here
        raise ValueError("Give the answer as one number")
    value, problem = text.lease_months(said) if field == "rent.lease_months" else text.area(said, city["area_unit"], city["locale"])
    if value is None:
        raise ValueError(f"{text.clean(said)!r} is not one clear number, so it cannot settle this. Leave it open until you know" if text.loose_words(said, lease=True)
                         else f"{problem or 'That is not a number above zero'}. Give the answer as one number")
    day, problem = text.day(learned_on, city["locale"])
    if problem or day is None or text.clean(learned_on)[10:] and re.match(r"\d{4}-", text.clean(learned_on)):
        raise ValueError("Give the day you learned it")
    if date.fromisoformat(day) > text.local_day(now, city):
        raise ValueError("The day you learned it is in the future")
    latest, told = {}, {}
    for o, number, words in _statements(listing, field):
        latest[o["source_id"]] = (number, words)
        told[(o["source_id"], number, words)] = o["observed_at"]
    return contracts.require("resolution", {
        "schema_version": "1.0", "listing_id": listing["id"], "field": field, "value": value, "basis": basis, "learned_on": day, "decided_at": text.stamp(now, city),
        "note": text.clean(note), "rent": _rent(listing) if field == "rent.lease_months" else None,
        "evidence": [{"source_id": s, "value": number, "words": words, "observed_at": at, "latest": latest[s] == (number, words)} for (s, number, words), at in told.items()]})


def keep_answer(resolutions, new):
    """The list with this answer in place of an earlier one for the same fact."""
    return [r for r in resolutions if (r["listing_id"], r["field"]) != (new["listing_id"], new["field"])] + [new]


def remove_answer(resolutions, listing_id, field):
    left = [r for r in resolutions if (r["listing_id"], r["field"]) != (listing_id, field)]
    if len(left) == len(resolutions):
        raise ValueError("You have not settled that")
    return left


def standing(listing, resolution, city, now):
    """{"active", "reason", "since"}: whether the answer still holds, and if not, why not and what came in.

    reason is None, "source" (a source said something it had not said, and it is not this answer), "rent" (a lease length whose rent
    has changed) or "age". Reads can arrive in any order: what counts is when a source said it and whether the person had seen it.
    """
    field = resolution["field"]
    learned = datetime.combine(date.fromisoformat(resolution["learned_on"]), time(), ZoneInfo(city["timezone"]))
    seen = {(e["source_id"], e["value"], e["words"]) for e in resolution["evidence"]}
    weighed = {e["source_id"]: (e["value"], e["words"]) for e in resolution["evidence"] if e["latest"]}
    until = {e["source_id"]: datetime.fromisoformat(e["observed_at"]) for e in resolution["evidence"] if e["latest"]}

    def unseen(source_id, said, at):
        """Said on or after the day the answer was learned, and later than anything the person had from that source when they settled it."""
        return at >= learned and (source_id not in until or at > until[source_id] or at == until[source_id] and (source_id, *said) not in seen)
    told = sorted(((at, o["source_id"], (value, words)) for o, value, words in _statements(listing, field) for at in _reads(o)), key=lambda t: t[0])
    news, changed_mind = None, set()
    for at, source_id, said in told:
        if not unseen(source_id, said, at):
            continue
        if said != weighed.get(source_id):
            changed_mind.add(source_id)
        elif source_id not in changed_mind:
            continue        # the same claim again, which the person had already weighed
        if said != (resolution["value"], None):
            news = {"source_id": source_id, "value": said[0], "words": said[1], "observed_at": at.astimezone(ZoneInfo(city["timezone"])).isoformat()}
    if news:
        return {"active": False, "reason": "source", "since": news}
    then, today = resolution["rent"], _rent(listing)
    if field == "rent.lease_months" and today and not then:       # no rent was known; one becoming known is fine, that one changing is not
        if len({o["claims"][today["field"]] for o in listing["observations"] if o["source_id"] == today["source_id"] and today["field"] in o["claims"] and any(at >= learned for at in _reads(o))}) > 1:
            return {"active": False, "reason": "rent", "since": None}
    if then and today:
        def same(source_id, amount):
            return amount == then["amount"] if source_id == then["source_id"] else _same_rent(amount, then["amount"], listing["rent"]["required_fees"] or 0)
        since = datetime.fromisoformat(then["observed_at"])
        moved = any(not same(o["source_id"], o["claims"][then["field"]]) for o in listing["observations"] if o["source_id"] in (then["source_id"], today["source_id"]) and then["field"] in o["claims"]
                    and any(at >= learned and at > since for at in _reads(o)))
        if moved or today["field"] != then["field"] or not same(today["source_id"], today["amount"]):
            return {"active": False, "reason": "rent", "since": None}
    limit = GOOD_FOR_DAYS[field]
    if limit is not None and text.local_day(now, city) - date.fromisoformat(resolution["learned_on"]) > timedelta(days=limit):
        return {"active": False, "reason": "age", "since": None}
    return {"active": True, "reason": None, "since": None}


def answers(listing, resolutions, city, now):
    """{field: {"resolution", "active", "reason", "since"}} for this home."""
    return {r["field"]: {"resolution": r, **standing(listing, r, city, now)} for r in resolutions if r["listing_id"] == listing["id"]}


def say(field, value, words, unit):
    if words:
        return f"“{words}”"
    return f"{value:g} months" if field == "rent.lease_months" else f"{value:,g} {unit.replace('sqft', 'sq ft').replace('sqm', 'sq m')}"


def explain(answer, unit, name=str):
    """One sentence about an answer. `name` turns a source id into words."""
    r = answer["resolution"]
    value = say(r["field"], r["value"], None, unit)
    if answer["active"]:
        others = [e for e in r["evidence"] if e["latest"] and (e["value"], e["words"]) != (r["value"], None)]
        said = "; ".join(f"{name(e['source_id'])} said {say(r['field'], e['value'], e['words'], unit)}" for e in others)
        return f"Your answer: {value}. {BASES[r['basis']].capitalize()} on {r['learned_on']}" + (f". Before that, {said}" if said else "")
    new = answer["since"]
    why = {"source": lambda: f"{name(new['source_id'])} said {say(r['field'], new['value'], new['words'], unit)} on {new['observed_at'][:10]}",
           "rent": lambda: "the rent has changed since", "age": lambda: f"it is more than {GOOD_FOR_DAYS[r['field']]} days old"}[answer["reason"]]()
    return f"Your answer of {value} from {r['learned_on']} no longer settles this: {why}"
