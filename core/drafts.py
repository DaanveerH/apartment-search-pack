"""Messages for the person to read, change and send themselves. This module has no way to send anything.

Drafts are off until preferences["contact"]["drafts_enabled"] is true. A draft uses only what a source published about the
home, plus the signature. Budget, workplaces, commutes, other people and private notes never go into one.
"""
import copy
from datetime import date, datetime, timedelta

from aptsearch import contracts, rules

from . import resolutions as settled
from . import text
from .listings import ENDED, label, stated

KINDS = ("inquiry", "tour_request", "follow_up", "decline")
QUESTIONS = {"rent.gross": "What is the listed monthly rent?", "rent.required_fees": "What does it come to each month with every required fee?",
             "available_from": "When could a lease start?", "rent.lease_months": "What lease lengths do you offer?", "size.bedrooms": "How many bedrooms does it have?",
             "size.area": "What is the floor area?", "unit": "Which unit is it?"}
FEATURE_QUESTIONS = {"outdoor": "Does it have outdoor space, and is that private?", "laundry": "Is there laundry in the home or in the building?",
                     "view": "What does it look out on?", "elevator": "Is there an elevator?", "step_free": "Is the way in step-free?", "pets": "Are pets allowed?",
                     "furnished": "Does it come furnished?", "cooling": "Is there air conditioning?", "dishwasher": "Is there a dishwasher?", "parking": "Is there parking?"}
MAX_QUESTIONS = 5


class Drafts:
    """The DraftWriter port."""

    def __init__(self, city):
        self.city = city

    def write(self, kind, preferences, listing, now, follows=None, channel=None, times=(), resolutions=()):
        """times: when the person says they could visit, in their own words. None are ever made up."""
        if kind not in KINDS:
            raise ValueError(f"kind is one of {', '.join(KINDS)}")
        if preferences["contact"]["drafts_enabled"] is not True:
            raise PermissionError("Drafts are off. Turn them on in your preferences first.")
        if not listing["city_id"] == preferences["city_id"] == self.city["id"]:
            raise ValueError("The listing, the preferences and the city do not belong together")
        if listing["status"] in ENDED and kind != "decline":
            raise ValueError(f"{label(listing)} is {listing['status'].replace('_', ' ')}, so there is nothing to ask about")
        if (kind == "follow_up") != (follows is not None):
            raise ValueError("A follow-up needs the message it follows" if kind == "follow_up" else "Only a follow-up follows another message")
        if follows and (follows["kind"] == "decline" or follows["status"] != "sent_by_user" or follows["listing_id"] != listing["id"]):
            raise ValueError("A follow-up needs a message about this home that you marked as sent, and not one that said no")
        times = [times] if isinstance(times, str) else list(times)
        mine = settled.answers(listing, resolutions, self.city, now)
        to = copy.deepcopy(listing["contact"])
        channel = channel or (follows["channel"] if follows else "email" if to and to["email"] else "web_form")
        body, asks, facts = getattr(self, f"_{kind}")(listing, preferences, follows, [t for t in map(text.clean, times) if t], now, mine)
        signature = text.clean(preferences["contact"]["signature"])
        lines = ["Hello,", "", *body, "", "Thank you" + ("," if signature else ""), *([signature] if signature else [])]
        subject = label(listing) if listing["unit"] else listing["building"]["name"] or listing["building"]["address"]
        subject += {"follow_up": ", following up", "tour_request": ", request to visit", "decline": ", no longer interested"}.get(kind, "")
        at = text.stamp(now, self.city)
        return contracts.require("draft", {
            "schema_version": "1.0", "id": text.make_id("draft", kind, listing["id"][:60], text.short_hash(at, listing["id"], kind, *times)),
            "listing_id": listing["id"], "kind": kind, "channel": channel, "to": to, "subject": None if channel == "phone_script" else text.clean(subject),
            "body": "\n".join(lines), "asks": asks, "facts_used": [{"field": f, "observation_id": listing["field_sources"][f]} for f in facts],
            "status": "draft", "created_at": at, "marked_sent_at": None, "follows": follows["id"] if follows else None, "follow_up_on": None})

    def _home(self, l):
        """How the message names the home, and the facts that takes."""
        facts = [f for f in ("unit", "building.name") if f in l["field_sources"]]
        if l["building"]["name"] is None:
            facts.append("building.address")
        place = l["building"]["name"] or l["building"]["address"].split(",")[0]
        return (f"{l['unit']} at {place}" if l["unit"] else f"the home at {place}"), facts

    def _inquiry(self, l, prefs, _follows, times, now, mine, visit=False):
        home, facts = self._home(l)
        gross, net = l["rent"]["gross"], l["rent"]["net_effective"]
        money = {k: text.money_text(v, l["rent"]["currency"]) for k, v in (("gross", gross), ("net", net))}
        seen = f"{money['gross']} a month, or {money['net']} net" if gross is not None and net is not None else f"{money['gross']} a month" if gross is not None \
            else f"{money['net']} a month net" if net is not None else None
        facts += [f for f in ("rent.gross", "rent.net_effective") if f in l["field_sources"]]
        body = [("I would like to visit " if visit else "I am interested in ") + home + "." + (f" I saw it listed at {seen}." if seen else "")]
        when = l["available_from"]
        questions = ["Is it still available" + (f" from {_long(when)}?" if when not in (None, "now") else "?")]
        if when not in (None, "now"):
            facts.append("available_from")
        asks = self._open_questions(l, prefs, now, mine)
        questions += [QUESTIONS.get(f) or FEATURE_QUESTIONS[f.removeprefix("features.")] for f in asks]
        if any(c["field"] == "rent.gross" for c in l["conflicts"]):
            questions.insert(1, "I have seen two rents quoted. Which one applies?")
        if visit and times:
            body.append("I could come " + (" or ".join(times) if len(times) < 3 else ", ".join(times[:-1]) + " or " + times[-1]) + ". Would any of those work?")
        elif visit:
            body.append("When could I come and see it?")
        return [*body, "", *(f"- {q}" for q in questions)], asks, facts

    def _tour_request(self, l, prefs, follows, times, now, mine):
        return self._inquiry(l, prefs, follows, times, now, mine, visit=True)

    def _follow_up(self, l, _prefs, follows, _times, _now, _mine):
        home, facts = self._home(l)
        sent = _long(datetime.fromisoformat(follows["marked_sent_at"]).date().isoformat())
        did = "I called" if follows["channel"] == "phone_script" else "I wrote"
        return [f"{did} on {sent} about {home}. Is it still available?" + (" I would still like to visit." if follows["kind"] == "tour_request" else "")], [], facts

    def _decline(self, l, _prefs, _follows, _times, _now, _mine):
        home, facts = self._home(l)
        return [f"I am no longer looking at {home}. Thank you for your time."], [], facts

    @staticmethod
    def _open_questions(l, prefs, now, mine):
        """Unknown fields worth asking about, the ones that could rule the home out first."""
        wants = sorted(prefs["wants"], key=lambda w: w["strength"] != "must")
        firm = [path for key, path in (("lease", "rent.lease_months"), ("size", "size.area")) if key in rules.firm(prefs)]
        unsettled = {path for path in firm if stated(l, path, now)["problem"]}      # said, but loosely, long ago or two ways
        fields = [f"features.{w['feature']}" for w in wants if w["strength"] == "must"] + firm + ["unit", "rent.gross"]
        fields += ["rent.required_fees"] if prefs["budget"]["include_required_fees"] else []
        fields += ["available_from"] + (["size.bedrooms"] if prefs["bedrooms"]["min"] else []) + (["size.area"] if prefs["min_area"] else [])
        fields += ["rent.lease_months"] if prefs["lease_months"]["min"] is not None or prefs["lease_months"]["max"] is not None else []
        fields += [f"features.{w['feature']}" for w in wants if w["strength"] != "must"]
        unsettled |= {path for path, answer in mine.items() if not answer["active"]}      # settled once, and open again
        done = {path for path, answer in mine.items() if answer["active"]}
        return [f for f in dict.fromkeys(fields) if f not in done and (f in unsettled or contracts.field(l, f) is None)][:MAX_QUESTIONS]


def _long(iso):
    d = date.fromisoformat(iso)
    return f"{d:%B} {d.day}"


# ---- after writing ------------------------------------------------------------------------

def changed_since(draft, listing):
    """Facts in the message that the listing no longer rests on. Look at these before sending."""
    return [f["field"] for f in draft["facts_used"] if listing["field_sources"].get(f["field"]) != f["observation_id"]]


def mark_ready(draft, listing):
    if draft["status"] != "draft":
        raise ValueError(f"This message is already {draft['status'].replace('_', ' ')}")
    if draft["listing_id"] != listing["id"]:
        raise ValueError("That is a different home")
    moved = changed_since(draft, listing)
    if moved or listing["status"] in ENDED and draft["kind"] != "decline":
        raise ValueError("Write this one again: " + (f"{', '.join(moved)} changed" if moved else f"the home is {listing['status'].replace('_', ' ')}"))
    return {**draft, "status": "ready"}


def mark_sent(draft, preferences, city, now, sent_at=None):
    """Records that the person sent it, and when to think about a follow-up. Call only because they said so."""
    if draft["status"] not in ("draft", "ready"):
        raise ValueError(f"This message is already {draft['status'].replace('_', ' ')}")
    at = text.aware(sent_at or now)
    if at > now:
        raise ValueError("That time is in the future")
    if at < datetime.fromisoformat(draft["created_at"]):
        raise ValueError("That is before the message was written")
    days = preferences["contact"]["follow_up_after_days"]
    due = None if days is None or draft["kind"] == "decline" else (text.local_day(at, city) + timedelta(days=days)).isoformat()
    return contracts.require("draft", {**draft, "status": "sent_by_user", "marked_sent_at": text.stamp(at, city), "follow_up_on": due})


def discard(draft):
    if draft["status"] == "sent_by_user":
        raise ValueError("You already sent this one")
    return {**draft, "status": "discarded"}


def due_follow_ups(drafts, listings, preferences, city, now):
    """Sent messages whose follow-up day has come, whose home is still around and that nothing has followed yet."""
    if preferences["contact"]["drafts_enabled"] is not True:
        return []
    homes, today = {l["id"]: l for l in listings}, text.local_day(now, city).isoformat()
    followed = {d["follows"] for d in drafts if d["status"] != "discarded"}
    declined = {d["listing_id"] for d in drafts if d["kind"] == "decline" and d["status"] == "sent_by_user"}
    return [d for d in drafts if d["status"] == "sent_by_user" and d["follow_up_on"] and d["follow_up_on"] <= today and d["id"] not in followed
            and d["listing_id"] in homes and d["listing_id"] not in declined and homes[d["listing_id"]]["status"] not in ENDED]
