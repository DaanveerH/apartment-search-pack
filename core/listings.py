"""Merges source records into listings, and keeps three things apart that look alike from outside:

    the check failed        nothing about any listing changes; only the source's own health does
    the read was partial    what it lists is used; what it lacks means nothing
    a full read lacks it    the first time is a question ("unconfirmed"), the second time is an answer ("gone")
"""
import copy
import json
import math
from datetime import datetime, timedelta

from aptsearch import contracts
from aptsearch.ports import FetchResult, NeedsSetup, SourceError

from . import text
from .ingest import allowed

MISSES_BEFORE_GONE = 2
MIN_GAP_MINUTES = 30        # two reads closer than this are one look, not two
STALE_AFTER_DAYS = 7
KEEP_READS = None           # keep every read timestamp in a run so late splits and replays stay exact; legacy runs may still be capped
ENDED = ("in_contract", "rented", "gone")
CLAIMABLE = tuple(contracts.claimable())
IN_WORDS = {"rent.lease_months": "rent.lease_note", "size.area": "size.area_note"}      # one number, or the source's words when it does not give one
WORDS = ("building.name", "rent.concession", "rent.fees_note", *IN_WORDS.values())      # two ways of saying a thing are not a disagreement
TERMS = ("rent.net_effective", "rent.concession", "rent.required_fees", "rent.fees_note")       # these belong to the rent they were quoted with
FEATURES = tuple(f.removeprefix("features.") for f in CLAIMABLE if f.startswith("features."))


class Listings:
    """The Pipeline port. `sources` is the source directory; it decides whose word wins and gives sources their names."""

    def __init__(self, city, sources=()):
        self.city, self.sources = city, {s["id"]: s for s in sources}

    # ---- merging one read ----------------------------------------------------------

    def merge(self, listings, result, source, now):
        """(listings, changes). Call only with a read that succeeded; use check_source to handle one that did not."""
        text.aware(now)
        self.sources = {**self.sources, source["id"]: source}
        out, changes = copy.deepcopy(list(listings)), Changes(now, self.city, source["id"])
        if any(l["city_id"] != self.city["id"] for l in out):
            raise ValueError("These listings belong to another city")
        touched, alias, left_out = set(), {}, False
        for record in result.records:
            contracts.require("source-record", record)
            if record["observation"]["source_id"] != source["id"]:
                raise ValueError(f"A record from {record['observation']['source_id']!r} was handed in as {source['id']!r}")
            if datetime.fromisoformat(record["observation"]["observed_at"]) > now + timedelta(minutes=5):
                changes.add("note", None, f"A home from {source['name']} was left out because its date is in the future.")
                left_out = True
                continue
            building, problem = self._building(out, record)
            if problem:
                changes.add("note", None, f"A home from {source['name']} was left out: {problem}.")
                left_out = True
                continue
            if record["building_id"]:
                alias[record["building_id"]] = building
            listing, problem = self._match(out, record, building, touched, result.records)
            if problem:
                changes.add("note", None, f"A home from {source['name']} was left out: {problem}.")
                left_out = True
                continue
            if listing is None:
                listing = self._new(record, building, {l["id"] for l in out})
                out.append(listing)
                self._see(listing, record, source, changes, new=True)
            else:
                self._see(listing, record, source, changes)
            touched.add(listing["id"])
        # An empty answer is more often a changed page than an empty building, so it never marks anything gone.
        if result.complete and source["coverage"]["complete"] and result.records and not result.skipped and not left_out:
            covered = {alias.get(b, b) for b in source["coverage"]["building_ids"]}
            read_at = max(_when(r["observation"]) for r in result.records)      # not `now`, so replaying an old read proves nothing new
            for listing in out:
                if listing["id"] in touched:
                    if read_at > datetime.fromisoformat(listing["last_checked_at"]):        # an old read cannot undo later misses
                        self._listed_after_all(listing)
                elif listing["building"]["id"] in covered:
                    self._miss(listing, source, read_at, changes)
        for listing in out:
            contracts.require("listing", listing)
        return out, changes.newest_first()

    def _building(self, listings, record):
        """(building id, problem). An address already known keeps the id it has, so commutes and exclusions stay attached."""
        id_, address = record["building_id"], record["observation"]["claims"].get("building.address")
        known = {l["building"]["id"]: l["building"]["address"] for l in listings}
        if id_ in known:
            return id_, None
        if address is None:
            return None, f"building {id_!r} is not known yet and no address was given"
        same = [b for b, a in known.items() if text.same_address(a, address)]
        if len(same) == 1:
            return same[0], None
        if len(same) > 1:
            return None, f"{address} matches more than one building; add the city or postal code"
        id_ = id_ or text.make_id(address.split(",")[0])
        return (text.make_id(id_, text.short_hash(address)) if id_ in known else id_), None

    @staticmethod
    def _match(listings, record, building, touched, records):
        """(listing or None, problem or None). A unit number decides; without one, only the same source's own key or link does."""
        o, at = record["observation"], _when(record["observation"])
        here = [l for l in listings if l["building"]["id"] == building]
        unit = text.unit_key(o["claims"].get("unit"))

        def same_entry(l):
            return any(p["source_id"] == o["source_id"] and (p["source_key"] == o["source_key"] if o["source_key"] else o["url"] and p["url"] == o["url"])
                       for p in l["observations"])
        if unit:
            exact = [l for l in here if text.unit_key(l["unit"]) == unit]
            if len(exact) > 1:
                return None, f"more than one saved home has unit {o['claims']['unit']!r}"
            if exact:
                return exact[0], None
            return next((l for l in here if l["unit"] is None and o["source_key"] and same_entry(l)), None), None

        available = [l for l in here if l["id"] not in touched]
        nameless = [l for l in available if l["unit"] is None]

        def alike_obs(p):
            return p["source_id"] == o["source_id"] and all(p[k] == o[k] for k in ("claims", "url", "note", "source_key", "method"))

        def heard_exact_id(l):
            return any(p["id"] == o["id"] and alike_obs(p)
                       and (at in _reads(p) or any(alike_obs(q) and at in _reads(q) for q in l["observations"]))
                       for p in l["observations"])

        # Already heard: exact id + matching payload + exact timestamp first, then exact read timestamp,
        # then unambiguous spanning run (covers legacy truncated runs without silently reassigning when multiple runs match).
        # Check `available` before filtering to `nameless` so replaying an old nameless read still finds a home that later gained a unit.
        if known := next((l for l in available if heard_exact_id(l)), None) \
                or next((l for l in available if any(alike_obs(p) and at in _reads(p) for p in l["observations"])), None):
            return known, None

        def same_building(r):
            bid = r["building_id"]
            if bid is not None and (bid == building or bid == record["building_id"]):
                return True
            if bid is not None and record["building_id"] is not None:
                return False
            addr_r, addr_o = r["observation"]["claims"].get("building.address"), o["claims"].get("building.address")
            return bool(addr_r and addr_o and text.same_address(addr_r, addr_o))

        spanning = [l for l in available if any(alike_obs(p) and _began(p) < at < _when(p) for p in l["observations"])]
        if len(spanning) == 1:
            return spanning[0], None
        if len(spanning) > 1:
            by_span_id = [l for l in spanning if any(p["id"] == o["id"] and alike_obs(p) and _began(p) < at < _when(p) for p in l["observations"])]
            if len(by_span_id) == 1:
                return by_span_id[0], None
            idx = next((i for i, r in enumerate(records) if r is record), 0)
            remaining_alike = sum(
                1 for r in records[idx:]
                if same_building(r) and _when(r["observation"]) == at and alike_obs(r["observation"])
            )
            if remaining_alike >= len(spanning):
                return spanning[0], None
            return None, "an earlier read matches more than one saved home on this building"

        def said(l):
            return max((p for p in l["observations"] if p["source_id"] == o["source_id"]), key=_when, default={"claims": None})["claims"]

        def other_key(l):
            """The source calls this home something else, so equal facts do not make them one home."""
            keys = {p["source_key"] for p in l["observations"] if p["source_id"] == o["source_id"]} - {None}
            return bool(o["source_key"] and keys) and o["source_key"] not in keys

        if o["source_key"]:
            keyed_nameless = [l for l in nameless if same_entry(l)]
            if keyed_nameless:
                return next((l for l in keyed_nameless if said(l) == o["claims"]), keyed_nameless[0]), None

        same = next((l for l in nameless if said(l) == o["claims"] and not other_key(l) and same_entry(l)), None) \
            or next((l for l in nameless if said(l) == o["claims"] and not other_key(l)), None)
        if same:
            return same, None
        if o["source_key"]:
            keyed_any = [l for l in available if same_entry(l)]
            if keyed_any:
                return next((l for l in keyed_any if said(l) == o["claims"]), keyed_any[0]), None
            return None, None
        # Several homes can share a building's link: never take one that another row of this read describes exactly.
        # Keep listing order when the read covers every eligible home; only when fewer rows remain, guard ambiguous
        # historical reads and prefer live unmissed homes over ended ones.
        others = [r["observation"]["claims"] for r in records if r is not record and same_building(r)]
        linked = [l for l in nameless if same_entry(l)]
        eligible = [l for l in linked if said(l) not in others]
        if not eligible:
            return None, None
        if len(eligible) == 1:
            return eligible[0], None
        idx = next((i for i, r in enumerate(records) if r is record), 0)
        reserved = [said(l) for l in linked if l not in eligible]
        remaining = sum(
            1 for r in records[idx:]
            if same_building(r) and not r["observation"]["claims"].get("unit") and not r["observation"]["source_key"]
            and r["observation"]["url"] == o["url"] and r["observation"]["claims"] not in reserved
        )
        if remaining >= len(eligible):
            return eligible[0], None
        if sum(1 for l in here if same_entry(l)) > 1:
            def latest_from_source(l):
                return max((_when(p) for p in l["observations"] if p["source_id"] == o["source_id"]), default=at)

            if all(at < latest_from_source(l) for l in eligible):
                def spans_different(l):
                    return any(p["source_id"] == o["source_id"] and _began(p) <= at < _when(p) for p in l["observations"])

                non_spanning = [l for l in eligible if not spans_different(l)]
                if len(non_spanning) == 1:
                    return non_spanning[0], None
                return None, "an earlier read at a shared link matches more than one saved home"
        live = [l for l in eligible if l["status"] not in ENDED]
        return sorted(live or eligible, key=lambda l: l["missed_checks"] > 0)[0], None

    def _new(self, record, building, taken):
        o = record["observation"]
        unit = o["claims"].get("unit")
        id_ = text.make_id(building, text.plain(text.unit_label(unit))) if unit else text.make_id(building, "unit-unknown", o["id"][-10:])
        while id_ in taken:
            id_ = text.make_id(id_, text.short_hash(id_, o["id"]))
        return {
            "schema_version": "1.0", "id": id_, "city_id": self.city["id"],
            "building": {"id": building, "name": None, "address": None, "neighborhood_id": None, "location": None}, "unit": None,
            "status": "unconfirmed",
            "rent": {"currency": self.city["currency"], "period": "month", "gross": None, "net_effective": None, "required_fees": None,
                     "concession": None, "lease_months": None},
            "size": {"bedrooms": None, "bathrooms": None, "area": None, "area_unit": self.city["area_unit"]}, "floor": None, "available_from": None,
            "features": dict.fromkeys(FEATURES), "contact": None, "links": [], "flags": [], "conflicts": [],
            "first_seen_at": o["observed_at"], "last_checked_at": o["observed_at"], "missed_checks": 0, "price_history": [], "observations": [],
            "field_sources": {}}

    def _see(self, l, record, source, changes, new=False):
        o, at = record["observation"], datetime.fromisoformat(record["observation"]["observed_at"])
        before = copy.deepcopy(l)
        current = new or at >= datetime.fromisoformat(l["last_checked_at"])
        trusted = self._rank(o) >= max((self._rank(p) for p in l["observations"]), default=0)
        kept, first_time = self._keep(l, o)
        if at < datetime.fromisoformat(l["first_seen_at"]):
            l["first_seen_at"] = o["observed_at"]
        # A building can warn about a home it never listed without advancing last_checked_at.
        if first_time and current:
            self._status(l, record, trusted)
            if at > datetime.fromisoformat(l["last_checked_at"]):
                l["last_checked_at"] = o["observed_at"]
        self._show(l)
        contact = record["contact"]
        if contact and (l["contact"] is None or current and self._rank(kept) >= self._rank(self._observation(l, l["contact"]["observation_id"]))):
            l["contact"] = {**contact, "observation_id": kept["id"]}
        if o["url"] and all(x["url"] != o["url"] for x in l["links"]):
            l["links"].append({"label": source["name"], "url": o["url"]})
        if new:
            rent = l["rent"]["gross"] if l["rent"]["gross"] is not None else l["rent"]["net_effective"]
            changes.add("new", l["id"], f"First saw {label(l)}" + ("." if rent is None else f" at {self._money(rent)}."))
        elif first_time and current:        # an old file can correct what is shown, but nothing has just happened to the home
            self._report(before, l, source, changes)

    def _keep(self, l, o):
        """Stores what a source said, whatever order its reads arrive in. Returns (the observation it is now part of, whether that is news).

        Saying the same thing several reads in a row makes one observation, a run, which keeps its id and the time of each read. A read that
        turns up later and says something else in the middle of a run splits it, because the source did change its mind there.
        """
        seen, at = l["observations"], _when(o)
        mine = sorted((p for p in reversed(seen) if p["source_id"] == o["source_id"]), key=_when)      # of two with one date, the later arrival is last

        def alike(p):
            return p is not None and p["source_id"] == o["source_id"] and all(p[k] == o[k] for k in ("claims", "url", "note", "source_key", "method"))

        if known := next((p for p in seen if p["id"] == o["id"]), None):
            if alike(known) and (at in _reads(known) or any(alike(q) and at in _reads(q) for q in mine)):
                return known, False
            if alike(known) and _began(known) <= at <= _when(known):
                _set_reads(known, [*_reads(known), at], o["observed_at"])
                return known, False
        if known := next((p for p in mine if alike(p) and at in _reads(p)), None):
            return known, False
        around = next((p for p in mine if _began(p) <= at < _when(p)), None)
        if alike(around):
            _set_reads(around, [*_reads(around), at], o["observed_at"])
            return around, False
        if around:
            reads = _reads(around)
            taken = {p["id"] for p in seen}
            before_id = text.make_id(o["source_id"], text.short_hash(around["id"], "until", o["observed_at"]))
            while before_id in taken:
                before_id = text.make_id(before_id, text.short_hash(before_id, o["id"]))
            before = {**copy.deepcopy(around), "id": before_id}
            _set_reads(before, [t for t in reads if t <= at])
            _set_reads(around, [t for t in reads if t > at])
            seen.insert(seen.index(around) + 1, before)
        else:
            earlier = next((p for p in reversed(mine) if _when(p) <= at), None)
            later = next((p for p in mine if _began(p) > at), None)
            if run := next((p for p in (earlier, later) if alike(p)), None):
                _set_reads(run, [*_reads(run), at], o["observed_at"])
                return run, True
        o = copy.deepcopy(o)
        taken = {p["id"] for p in seen}
        if o["id"] in taken:
            sig = json.dumps(o["claims"], sort_keys=True)
            o["id"] = text.make_id(o["id"], text.short_hash(o["source_id"], o["observed_at"], o["source_key"], o["url"], o["note"], o["method"], sig))
            while o["id"] in taken:
                o["id"] = text.make_id(o["id"], text.short_hash(o["id"], len(seen)))
        seen.insert(0, o)
        return o, True

    def _status(self, l, record, trusted):
        hint, was = record["status_hint"], l["status"]
        if hint in ("in_contract", "rented"):
            if trusted:
                l["status"] = hint
            elif was == "active":
                l["status"] = "unconfirmed"
        elif not trusted:
            pass            # a feed that still shows a home cannot overrule the building's own site
        elif hint == "active" or record["observation"]["method"] != "user_export" and was not in ("rented", "in_contract"):
            l["status"], l["missed_checks"] = "active", 0
        elif was in ("rented", "in_contract"):
            l["status"] = "unconfirmed"     # listed again, but nobody said the lease fell through
        # Otherwise a row in a saved file only shows it was listed once: an unconfirmed home stays unconfirmed.

    @staticmethod
    def _listed_after_all(l):
        """A full read lists it, though with a date too old to confirm it. That still breaks the run of misses."""
        if l["missed_checks"]:
            l["missed_checks"] = 0
            l["status"] = "unconfirmed" if l["status"] == "gone" else l["status"]
            l["flags"] = [f for f in l["flags"] if "No longer on" not in f["text"]] or [
                {"level": "warn", "text": "Listed again, but with an old date. Check that it is still available."}]

    def _miss(self, l, source, now, changes):
        last = datetime.fromisoformat(l["last_checked_at"])
        if l["status"] in ENDED or now <= last:
            return
        name = source["name"]
        if not any(o["source_id"] == source["id"] for o in l["observations"]):
            # It was never on this list, so it cannot have come off it.
            if l["status"] == "active":
                l["status"] = "unconfirmed"
            _flag(l, "warn", f"{name} does not list this home. It may be taken, so check before you plan a visit.", "does not list this home")
            return
        interval = source["limits"]["min_interval_minutes"]
        if l["missed_checks"] and now - last < timedelta(minutes=interval / 2 if interval else MIN_GAP_MINUTES):
            return
        l["missed_checks"] += 1
        l["last_checked_at"] = text.stamp(now, self.city)
        gone = l["missed_checks"] >= MISSES_BEFORE_GONE
        l["status"] = "gone" if gone else "unconfirmed"
        _flag(l, "warn", f"No longer on {name}" + ("." if gone else " as of the latest full check. One more check will settle it."), "No longer on")
        if gone:
            changes.add("gone", l["id"], f"{label(l)} is no longer on {name}, on {l['missed_checks']} full checks in a row.")

    def _report(self, before, l, source, changes):
        was, now = before["status"], l["status"]
        if was == "gone" and now != "gone":
            changes.add("back", l["id"], f"{label(l)} is listed again on {source['name']}.")
        elif was != now and now in ("in_contract", "rented"):
            changes.add("status", l["id"], f"{label(l)} is now {'in contract' if now == 'in_contract' else 'rented'}, per {source['name']}.")
        elif was in ("in_contract", "rented") and was != now:
            changes.add("back", l["id"], f"{source['name']} lists {label(l)} again. Ask whether it is really available.")
        for key, name in (("gross", "Listed rent"), ("net_effective", "Net rent")):
            old, new = before["rent"][key], l["rent"][key]
            if old is None or new is None or old == new:
                continue
            old_from = self._observation(before, before["field_sources"][f"rent.{key}"])["source_id"]
            new_from = self._observation(l, l["field_sources"][f"rent.{key}"])["source_id"]
            if old_from == new_from:
                words = f"{name} for {label(l)} {'dropped' if new < old else 'rose'} from {self._money(old)} to {self._money(new)}."
            else:       # two sources differing is not a price change
                words = f"{name} for {label(l)} is {self._money(new)} on {self.name(new_from)}; {self.name(old_from)} said {self._money(old)}."
            changes.add("price", l["id"], words)
            break

    # ---- choosing what to show -------------------------------------------------------

    def _rank(self, o):
        """The building's own source outranks everyone. Everyone else is equal, and the newest wins."""
        s = self.sources.get(o["source_id"])
        return int(bool(s) and s["kind"] == "official_building" and o["method"] != "manual_entry")

    def name(self, source_id):
        s = self.sources.get(source_id)
        return s["name"] if s else str(source_id or "the system")

    def _money(self, amount):
        return text.money_text(amount, self.city["currency"])

    @staticmethod
    def _observation(l, id_):
        return next(o for o in l["observations"] if o["id"] == id_)

    def _show(self, l):
        """Rebuilds every shown value, its source, the conflicts, the price history and the flags from the observations."""
        current = {}
        oldest_first = sorted(reversed(l["observations"]), key=_when)       # of two with one date, the one that arrived later wins
        for path in CLAIMABLE:
            latest = {}
            for o in oldest_first:
                if path in o["claims"]:
                    latest[o["source_id"]] = o
            current[path] = sorted(latest.values(), key=lambda o: (self._rank(o), _when(o)), reverse=True)
        for number, words in IN_WORDS.items():
            for a, b in ((number, words), (words, number)):
                newer = {o["source_id"]: oldest_first.index(o) for o in current[b]}
                current[a] = [o for o in current[a] if oldest_first.index(o) >= newer.get(o["source_id"], -1)]
        chosen = {path: found[0] for path, found in current.items() if found}
        unlisted = [f for f in l["flags"] if l["status"] != "active" and ("No longer on" in f["text"] or "does not list this home" in f["text"])]
        flags = list(unlisted)

        def flag(level, words):
            flags.append({"level": level, "text": words})
        old, fees = {}, 0
        for path in sorted((p for p in TERMS if p in chosen), key="rent.required_fees".__ne__):      # the fee first, since rents are compared with and without it
            live = [o for o in current[path] if not self._outdated(path, o, chosen, oldest_first, fees)]      # the best source whose word still goes with today's rent
            if not live:
                old[path] = chosen[path]
            elif path == "rent.required_fees":
                fees = live[0]["claims"][path]
            current[path] = live
        for path in TERMS:
            if current[path]:
                chosen[path] = current[path][0]
            else:
                chosen.pop(path, None)
        if set(old) != {"rent.fees_note"} and old or old and "rent.required_fees" not in chosen:     # an old note is no loss once the fee is stated anew
            who = self.name(next(old[p] for p in TERMS if p in old)["source_id"])
            flag("warn", self._ended(chosen, {path: o["claims"][path] for path, o in old.items()}, who))
        l["conflicts"] = []
        for path, found in current.items():
            if path not in chosen or path in WORDS or path.startswith("feature_details."):
                continue
            shown = chosen[path]
            others = [o for o in found if o is not shown and not _agree(path, o, shown, fees, self.city)]
            if others:
                says = "; ".join(f"{self.name(o['source_id'])} said {self._words(path, o['claims'][path])} on {o['observed_at'][:10]}" for o in (shown, *others))
                l["conflicts"].append({"field": path, "observation_ids": [shown["id"], *(o["id"] for o in others)], "note": f"{says}."})
        l["field_sources"] = {path: o["id"] for path, o in chosen.items()}
        for path in CLAIMABLE:
            node, leaf = l, path
            if "." in path:
                parent, leaf = path.split(".")
                # Fields the contract added later are optional, so they appear only once somebody has said something.
                node = l.setdefault(parent, {}) if path in chosen else l.get(parent, {})
            if path in chosen:
                node[leaf] = copy.deepcopy(chosen[path]["claims"][path])
            elif path in IN_WORDS.values():
                node.pop(leaf, None)
            elif leaf in node:
                node[leaf] = None
        self._price(l, chosen)
        if any(c["field"] == "rent.gross" for c in l["conflicts"]):
            flag("warn", "Two rents are quoted. Ask which applies.")
        if l["rent"]["gross"] is None and l["rent"]["net_effective"] is not None:
            flag("info", "Only the net rent is published. Ask for the listed rent, which is what most months cost.")
        if l["unit"] is None:
            flag("info", "The unit number is not known, so this may be the same home as another entry.")
        if l["status"] == "unconfirmed" and not unlisted:
            exports = all(o["method"] == "user_export" for o in l["observations"])
            flag("warn", "Only seen in your export. Check that it is still available." if exports else "Sources do not agree that this is available. Check first.")
        l["flags"] = flags

    @staticmethod
    def _outdated(path, said, chosen, oldest_first, fees):
        """Whether the listed rent has moved on since `said` quoted this term. Silence about a term at the same rent ends nothing."""
        price = "rent.gross" if "rent.gross" in chosen else "rent.net_effective"
        shown = chosen.get(price)
        if shown is None or path == price:
            return False
        now, quotes = shown["claims"][price], [o for o in oldest_first if price in o["claims"]]

        def by_then(o):
            """Whether the source was already quoting this rent when the term was last stated."""
            if o["source_id"] == said["source_id"] and _began(o) == _when(said):
                return oldest_first.index(o) <= oldest_first.index(said)
            return _began(o) <= _when(said)
        for source_id in {said["source_id"], shown["source_id"]}:       # one source naming a new rent, even one that has changed back since
            theirs = [o for o in quotes if o["source_id"] == source_id]
            since = [o for o in theirs if by_then(o)][-1:] + [o for o in theirs if not by_then(o)]
            if len({o["claims"][price] for o in since}) > 1:
                return True
        if path not in ("rent.net_effective", "rent.concession"):
            return False        # two sources that quote different rents: a fee is charged whichever is right
        if path == "rent.net_effective" and said["claims"][path] > now:
            return True
        then = [o for o in quotes if by_then(o)]
        basis = [o for o in then if o["source_id"] == said["source_id"]][-1:] or then
        return bool(basis) and not any(_same_rent(o["claims"][price], now, fees) for o in basis)

    def _ended(self, chosen, old, who):
        """What to tell the person about terms that went with an earlier rent."""
        price = "rent.gross" if "rent.gross" in chosen else "rent.net_effective"
        words = f"{'Listed' if price == 'rent.gross' else 'Net'} rent is now {self._money(chosen[price]['claims'][price])}, so "
        net, offer, fee = (old.get(p) for p in TERMS[:3])
        if net is not None:
            words += f"the net rent of {self._money(net)} from {who} no longer applies. Ask for the current concession."
            words += f" It was \u201c{offer}\u201d." if offer else ""
        elif offer:
            words += f"the earlier offer from {who}, \u201c{offer}\u201d, may have ended. Ask for the current concession."
        if fee is not None or not (net is not None or offer):
            amount = f"required fees of {self._money(fee)}" if fee is not None else "note about fees"
            words += f" The {amount} went with the earlier rent. Ask what applies now." if net is not None or offer else f"the earlier {amount} may have changed. Ask what applies now."
        return words

    @staticmethod
    def _price(l, chosen):
        shown = {"gross": l["rent"]["gross"], "net_effective": l["rent"]["net_effective"]}
        source = max((chosen[p] for p in ("rent.gross", "rent.net_effective") if p in chosen), key=_when, default=None)
        last = l["price_history"][-1] if l["price_history"] else None
        if source and (last is None or any(last[k] != v for k, v in shown.items())):
            l["price_history"].append({"at": source["observed_at"], **shown, "observation_id": source["id"]})

    def _words(self, path, value):
        if path in ("rent.gross", "rent.net_effective", "rent.required_fees"):
            return self._money(value)
        return f"{value['lat']}, {value['lng']}" if isinstance(value, dict) else str(value).replace("_", " ")


def _when(o):
    return datetime.fromisoformat(o["observed_at"])


def _reads(o):
    """When the source said this, oldest first."""
    return [datetime.fromisoformat(t) for t in (*o.get("earlier_reads", ()), o["observed_at"])]


def _began(o):
    return _reads(o)[0]


def _set_reads(o, times, new=None):
    """Keeps every distinct read timestamp in the run, oldest first, as originally written."""
    written = {datetime.fromisoformat(t): t for t in (*([new] if new else []), *o.get("earlier_reads", ()), o["observed_at"])}
    *earlier, last = (written[t] for t in sorted(set(times)))
    o["observed_at"] = last
    o.pop("earlier_reads", None)
    if earlier:
        o["earlier_reads"] = earlier if KEEP_READS is None or len(earlier) <= KEEP_READS else [earlier[0], *earlier[1 - KEEP_READS:]]


def _same_rent(a, b, fees):
    """Some sources quote rent before required fees and some after. Those are one price."""
    return a == b or bool(fees) and abs(abs(a - b) - fees) <= max(1, fees * 0.1)


def _agree(path, a, b, fees, city):
    x, y = a["claims"][path], b["claims"][path]
    if path == "building.address":
        return text.same_address(x, y)
    if path == "unit":
        return text.unit_key(x) == text.unit_key(y)
    if path == "building.location":
        return metres(x, y) < 150
    if path == "rent.gross":
        return _same_rent(x, y, fees)
    if path == "available_from" and "now" in (x, y) and x != y:
        return max(x, y) == "now" and min(x, y) <= text.local_day(max(_when(a), _when(b)), city).isoformat()
    return x == y


def _flag(l, level, words, replaces):
    l["flags"] = [{"level": level, "text": words}] + [f for f in l["flags"] if replaces not in f["text"]]


def metres(a, b):
    dy, dx = math.radians(b["lat"] - a["lat"]), math.radians(b["lng"] - a["lng"]) * math.cos(math.radians((a["lat"] + b["lat"]) / 2))
    return 6_371_000 * math.hypot(dy, dx)


def label(l):
    """'Gull Tower 12C'"""
    place = l["building"]["name"] or l["building"]["address"].split(",")[0]
    return f"{place} {l['unit']}" if l["unit"] else f"{place} (unit not known)"


class Changes:
    def __init__(self, now, city, source_id):
        self.at, self.source_id, self.items = text.stamp(now, city), source_id, []

    def add(self, kind, listing_id, words):
        id_ = text.make_id(kind, self.at[:10], text.short_hash(self.at, self.source_id, listing_id, kind, words, len(self.items)))
        self.items.append({"id": id_, "at": self.at, "type": kind, "listing_id": listing_id, "source_id": self.source_id, "text": words})

    def newest_first(self):
        return self.items[::-1]


# ---- freshness -------------------------------------------------------------------------

def last_seen(listing):
    """When any source last said this home exists. Not last_checked_at, which also moves when a check does not find it."""
    return max((o for o in listing["observations"] if o["method"] != "derived"), key=_when, default={"observed_at": listing["first_seen_at"]})["observed_at"]


def freshness(listing, now, stale_after_days=STALE_AFTER_DAYS):
    seen = last_seen(listing)
    days = text.days_between(seen, text.aware(now))
    return {"last_seen_at": seen, "days": days, "stale": days > stale_after_days,
            "text": "Seen today" if days == 0 else f"Last seen {days} day{'s' * (days != 1)} ago"}


def provisional(listing, now):
    """{"as_of", "days", "text"} for a home known only from files the person saved, or None once anything else has seen it."""
    seen = [o for o in listing["observations"] if o["method"] != "derived"]
    if not seen or any(o["method"] != "user_export" for o in seen):
        return None
    as_of = last_seen(listing)
    days = text.days_between(as_of, text.aware(now))
    age = "from today" if days == 0 else f"{days} day{'s' * (days != 1)} old"
    return {"as_of": as_of, "days": days, "text": f"Provisional: only in a file you saved, {age}. Nothing has checked it since."}


def stated(listing, path, now, stale_after_days=STALE_AFTER_DAYS):
    """What is known about the lease length or the floor area, and why it cannot be relied on if it cannot.

    {"value", "problem", "words", "source_id", "observed_at", "days", "others"}. problem is None only for one number that a source stated,
    that no source disputes or puts loosely, that was seen lately and, for a lease, that was quoted with the rent now shown. Otherwise it is
    unknown, disputed, unclear, derived, other_rent or stale, and the value may be shown but must not rule a home out.
    """
    words_path = IN_WORDS[path]
    oldest_first = sorted(reversed(listing["observations"]), key=_when)
    latest = {o["source_id"]: o for o in oldest_first if path in o["claims"] or words_path in o["claims"]}
    value, id_ = contracts.field(listing, path), listing["field_sources"].get(path)
    out = {"value": value, "problem": None, "words": None, "source_id": None, "observed_at": None, "days": None, "others": []}

    def because(problem, o, **more):
        return {**out, "problem": problem, "source_id": o["source_id"], "observed_at": o["observed_at"],
                "days": text.days_between(o["observed_at"], text.aware(now)), **more}
    loose = [o for o in latest.values() if words_path in o["claims"]]
    if value is None and not loose:
        return {**out, "problem": "unknown"}
    if loose:
        newest = max(loose, key=_when)
        return because("unclear", newest, words=newest["claims"][words_path])
    shown = next(o for o in listing["observations"] if o["id"] == id_)
    others = [{"value": o["claims"][path], "source_id": o["source_id"], "observed_at": o["observed_at"]} for o in latest.values() if o["claims"][path] != value]
    if others:
        return because("disputed", shown, others=others)
    heard = [o for o in latest.values() if o["method"] != "derived"]
    if not heard:
        return because("derived", shown)
    freshest = max(heard, key=_when)
    if path == "rent.lease_months":
        # A lease length is part of an offer, like a concession: it goes with its own source's rent, before or after fees.
        chosen, fees = {p: next(o for o in listing["observations"] if o["id"] == i) for p, i in listing["field_sources"].items()}, listing["rent"]["required_fees"] or 0
        live = [o for o in heard if not Listings._outdated("rent.concession", o, chosen, oldest_first, fees)]
        if not live:
            return because("other_rent", freshest)
        freshest = max(live, key=_when)
    return because("stale" if text.days_between(freshest["observed_at"], text.aware(now)) > stale_after_days else None, freshest)


def lapsed_terms(listing):
    """{field: last value} for a net rent, concession or fees that were quoted with an earlier rent and are no longer shown.
    Where sources named different fees, the highest is given, because that is the one that could matter."""
    out = {}
    for path in TERMS:
        latest = {o["source_id"]: o for o in sorted(reversed(listing["observations"]), key=_when) if path in o["claims"]}
        if latest and path not in listing["field_sources"]:
            newest = max(latest.values(), key=_when)["claims"][path]
            out[path] = max(o["claims"][path] for o in latest.values()) if path == "rent.required_fees" else newest
    return out


def field_provenance(listing, sources=()):
    """{field: {"value", "source", "method", "observed_at", "url"}} for showing where each fact came from."""
    names, obs = {s["id"]: s["name"] for s in sources}, {o["id"]: o for o in listing["observations"]}
    return {path: {"value": contracts.field(listing, path), "source": names.get(obs[id_]["source_id"], obs[id_]["source_id"]), "method": obs[id_]["method"],
                   "observed_at": obs[id_]["observed_at"], "url": obs[id_]["url"]} for path, id_ in listing["field_sources"].items()}


# ---- one check of one source ----------------------------------------------------------------

def check_source(pipeline, listings, adapter, context, previous=None):
    """Runs an adapter and merges what it found. Returns (listings, changes, health).

    A failed check returns the listings exactly as they were. `health` belongs to the source, not to any home:
    {"source_id", "status": ok|error|blocked|needs_setup, "last_attempt_at", "last_ok_at", "failures", "message", "skipped"}.
    """
    source, at = contracts.require("source", adapter.source), text.stamp(context.now, context.city)
    health = {"source_id": source["id"], "status": "ok", "last_attempt_at": at, "last_ok_at": (previous or {}).get("last_ok_at"), "failures": 0,
              "message": "", "skipped": []}
    try:
        refusal = allowed(source, source["access"]["method"])
        if refusal:
            raise SourceError(refusal)
        missing = [name for name in source["requires_env"] if not context.env.get(name)]
        if missing:
            raise NeedsSetup(f"{source['name']} needs {', '.join(missing)}.")
        result = adapter.fetch(context)
        if not isinstance(result, FetchResult):
            raise TypeError("no FetchResult")
        for record in result.records:
            contracts.require("source-record", record)
    except Exception as exc:        # a broken adapter is a failed check too, never news about a home
        known = isinstance(exc, SourceError)
        health.update(status=exc.status if known else "error", failures=(previous or {}).get("failures", 0) + 1,
                      message=str(exc) if known else f"{source['name']} answered with something this could not read ({type(exc).__name__}).")
        return listings, [], health
    merged, changes = pipeline.merge(listings, result, source, context.now)
    health.update(last_ok_at=at, message=result.note, skipped=list(result.skipped))
    return merged, changes, health
