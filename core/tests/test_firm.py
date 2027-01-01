import copy
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from aptsearch import contracts
from core import Drafts, ExportFile, Listings, Shortlist, manual_entry, stated, to_preferences, script_for, user_source
from core import text
from core.interview import read_answer
from core.tests.support import CITY, NOW, context, export, one, prefs, read, record, source

DAY = timedelta(days=1)
SITE, FEED, HAND = source(), source("feed", "aggregator", complete=False), user_source("hand", "Added by hand", CITY, "manual_entry")
SOURCES = [SITE, FEED, HAND]


def want(lease=None, least=None, **more):
    """Preferences with nothing else that could decide a home."""
    lo, hi = lease or (None, None)
    return prefs(destinations=[], wants=[], budget__basis="gross", bedrooms={"min": 0, "max": None}, move_in={"earliest": None, "latest": None}, **{
        "lease_months": {"min": lo, "max": hi, **({"strength": "must"} if lease else {})}, "min_area": least, **({"min_area_strength": "must"} if least else {}), **more})


def home(*reads):
    """reads: (source, day, claims)"""
    out = []
    for src, day, claims in reads:
        at = NOW + day * DAY
        out, _ = Listings(CITY, SOURCES).merge(out, read(src, record(src, at=at, **claims), complete=False), src, NOW + 40 * DAY)
    return out[0]


def judge(listing, preferences, now=NOW):
    entry = Shortlist(sources=SOURCES).shortlist(CITY, preferences, [listing], [], {}, now)["entries"][0]
    return entry, {g["key"]: g for g in entry["gates"]}


class OnlyWhenChosen(unittest.TestCase):
    def test_older_preferences_behave_as_before(self):
        l = home((SITE, 0, {"rent__lease_months": 6, "size__area": 300}))
        for strength in ({}, {"min_area_strength": "prefer"}):
            soft = want(**strength)
            soft.update(lease_months={"min": 12, "max": None, **({"strength": "prefer"} if strength else {})}, min_area=600)
            entry, gates = judge(l, contracts.require("preferences", soft))
            self.assertEqual((entry["verdict"], {"lease", "size"} & set(gates)), ("fit", set()))
        firm, _ = judge(l, want((12, None), 600))
        self.assertEqual((firm["verdict"], firm["score"]), ("miss", entry["score"]))       # choosing "firm" changes the verdict, not the score

    def test_skipping_the_questions_sets_nothing(self):
        p = to_preferences(script_for(CITY), {"budget": {"hard-max": 3000}, "timing": {"lease-min": 12}, "home": {"min-area": "600 sq ft"}}, CITY, NOW)
        self.assertEqual((p["lease_months"], p["min_area"], "min_area_strength" in p), ({"min": 12, "max": None}, 600, False))
        self.assertLessEqual({"lease_months.strength", "min_area_strength"}, {a["field"] for a in p["assumptions"]})
        p = to_preferences(script_for(CITY), {"budget": {"hard-max": 3000}, "timing": {"lease-min": 12, "lease-firm": "must"}}, CITY, NOW)
        self.assertEqual(p["lease_months"]["strength"], "must")
        with self.assertRaises(ValueError):
            to_preferences(script_for(CITY), {"budget": {"hard-max": 3000}, "home": {"min-area-firm": "must"}}, CITY, NOW)      # firm about what?
        area = next(q for s in script_for(CITY)["sections"] for q in s["questions"] if q["id"] == "min-area")
        for said in ("0", "about 600", "60 sqm", "600.5"):
            self.assertIsNone(read_answer(area, said, CITY)[0], said)
        lease = next(q for s in script_for(CITY)["sections"] for q in s["questions"] if q["id"] == "lease-min")
        self.assertEqual(read_answer(lease, "12 Months", CITY), (12, None))


class Boundaries(unittest.TestCase):
    def test_a_number_on_the_limit_is_accepted(self):
        for claims, lease, least, key, wanted in (
                ({"rent__lease_months": 12}, (12, 18), None, "lease", True), ({"rent__lease_months": 18}, (12, 18), None, "lease", True), ({"rent__lease_months": 11}, (12, 18), None, "lease", False),
                ({"rent__lease_months": 19}, (12, 18), None, "lease", False), ({"rent__lease_months": 1}, (None, 1), None, "lease", True), ({"rent__lease_months": 24}, (12, None), None, "lease", True),
                ({"size__area": 600}, None, 600, "size", True), ({"size__area": 599.99}, None, 600, "size", False), ({"size__area": 600.01}, None, 600, "size", True)):
            entry, gates = judge(home((SITE, 0, claims)), want(lease, least))
            self.assertIs(gates[key]["result"], wanted, claims)
            self.assertEqual(entry["verdict"], "fit" if wanted else "miss")
            self.assertIn("Tower Site on 2030-01-10", gates[key]["note"])

    def test_age(self):
        l = home((SITE, 0, {"rent__lease_months": 6, "size__area": 300}))
        for days, wanted in ((7, False), (8, None)):
            entry, gates = judge(l, want((12, None), 600), NOW + days * DAY)
            self.assertEqual({gates[k]["result"] for k in ("lease", "size")}, {wanted}, days)
        self.assertIn("8 days ago. Ask whether it still holds", gates["size"]["note"])
        self.assertEqual(entry["verdict"], "check")

    def test_a_home_seen_today_does_not_freshen_an_old_number(self):
        l = home((SITE, 0, {"size__area": 300}), (SITE, 10, {}))
        entry, gates = judge(l, want(None, 600), NOW + 10 * DAY)
        self.assertEqual((gates["availability"]["result"], gates["size"]["result"]), (True, None))


class Questions(unittest.TestCase):
    """Everything short of one clear, current number."""

    def ask(self, l, problem, says, path="size.area", now=NOW):
        key = "size" if path == "size.area" else "lease"
        for p in (want((12, None), 600), want((1, None), 1)):       # neither a no nor a yes, whichever side of the limit it is on
            entry, gates = judge(l, p, now)
            self.assertIsNone(gates[key]["result"], says)
            self.assertIn(says, gates[key]["note"])
            self.assertEqual(entry["verdict"], "check")
        self.assertEqual(stated(l, path, now)["problem"], problem)

    def test_not_stated(self):
        l = home((SITE, 0, {}))
        self.ask(l, "unknown", "Size not stated")
        self.ask(l, "unknown", "Lease length not stated", "rent.lease_months")

    def test_two_sources_disagree(self):
        l = home((FEED, 0, {"size__area": 300}), (SITE, 0, {"size__area": 310}))
        self.ask(l, "disputed", "310 sq ft from Tower Site on 2030-01-10; 300 sq ft from Feed")
        old = home((FEED, -30, {"rent__lease_months": 6}), (SITE, 0, {"rent__lease_months": 7}))
        self.ask(old, "disputed", "Sources disagree", "rent.lease_months")

    def test_two_sources_agree(self):
        l = home((SITE, 0, {"size__area": 300}), (FEED, 9, {"size__area": 300}))
        self.assertIs(judge(l, want(None, 600), NOW + 10 * DAY)[1]["size"]["result"], False)      # the newer of two that agree counts

    def test_words_instead_of_a_number(self):
        self.ask(home((SITE, 0, {"size__area_note": "about 300"})), "unclear", "“about 300”, from Tower Site")
        self.ask(home((SITE, -1, {"rent__lease_months": 6}), (SITE, 0, {"rent__lease_note": "6 to 18 months"})), "unclear", "“6 to 18 months”", "rent.lease_months")
        self.ask(home((SITE, 0, {"size__area": 300}), (FEED, 0, {"size__area_note": "300-650"})), "unclear", "“300-650”, from Feed")
        self.ask(home((SITE, 0, {"size__area": 300, "size__area_note": "up to 700"})), "unclear", "up to 700")

    def test_a_clear_number_replaces_the_same_sources_words(self):
        l = home((SITE, -1, {"rent__lease_note": "flexible"}), (SITE, 0, {"rent__lease_months": 6}))
        self.assertEqual(l["rent"]["lease_months"], 6)
        self.assertNotIn("lease_note", l["rent"])
        self.assertIs(judge(l, want((12, None)))[1]["lease"]["result"], False)

    def test_worked_out_by_the_system(self):
        l = copy.deepcopy(home((SITE, 0, {"size__area": 300})))
        l["observations"][0].update(method="derived", source_id=None)
        self.ask(contracts.require("listing", l), "derived", "was worked out, not stated")

    def test_a_lease_quoted_with_another_rent(self):
        l = home((SITE, 0, {"rent__lease_months": 6}), (SITE, 1, {"rent__gross": 3200}))
        self.ask(l, "other_rent", "went with a different rent", "rent.lease_months", NOW + DAY)
        self.assertEqual(l["rent"]["lease_months"], 6)      # still shown; it just cannot decide
        theirs = (FEED, 0, {"rent__lease_months": 6})
        for l in (home(theirs, (SITE, 1, {"rent__gross": 3200})), home((SITE, 0, {"rent__gross": 3200}), theirs), home((SITE, 0, {"rent__lease_months": 6}), (SITE, 1, {"rent__gross": 3200}), (FEED, 1, {"rent__lease_months": 6}))):
            self.ask(l, "other_rent", "went with a different rent", "rent.lease_months", NOW + DAY)        # another source's rent is another rent too
        fee = home((SITE, 0, {"rent__gross": 3050, "rent__required_fees": 50}), theirs)
        self.assertIs(judge(fee, want((12, None)))[1]["lease"]["result"], False)     # the same rent, quoted before and after the fee
        call = home((SITE, 0, {}), (HAND, 1, {"rent__gross": None, "rent__lease_months": 6}))
        self.assertIs(judge(call, want((12, None)), NOW + DAY)[1]["lease"]["result"], False)     # said on the phone about today's rent
        again = home((SITE, 0, {"rent__lease_months": 6}), (SITE, 1, {"rent__gross": 3200, "rent__lease_months": 6}))
        self.assertIs(judge(again, want((12, None)), NOW + DAY)[1]["lease"]["result"], False)
        size = home((SITE, 0, {"size__area": 300}), (SITE, 1, {"rent__gross": 3200}))
        self.assertIs(judge(size, want(None, 600), NOW + DAY)[1]["size"]["result"], False)       # a home does not shrink with its rent


class Importing(unittest.TestCase):
    def test_what_a_cell_says(self):
        for said in ("12-18 months", "12 to 18", "6, 12 or 18 months", "12+", "flexible", "Month-to-month", "at least 12 months", "12 month min", "12 months or longer", "> 12 months", "≥12", "12mo+", "12 months+", "unbefristet", "mind. 12 Monate"):
            self.assertIsNone(text.lease_months(said)[0], said)
            self.assertEqual(text.loose_words(said, lease=True), said)
        for said in ("about 650", "~650 sqft", "600-700", "600 – 700 sq ft", "approx. 650 sf", "up to 700", "650+ sqft", "650 sq ft+", "c. 650", "± 650", "650ish", ">600", "600 or so", "650 (est.)", "etwa 52", "rund 52 qm"):
            self.assertIsNone(text.area(said, "sqft")[0], said)
            self.assertEqual(text.loose_words(said), said)
        for said in ("yes", "lots", "ask", "60 sqm", "1,200 sqm", "650,5 sqft", "2030-01-10", "2030-01-10T09:00:00Z", "01/15/2030", "15.01.2030", "-650", "-1,200", 650):
            self.assertIsNone(text.loose_words(said), said)
        for said, unit, locale, size in (("1,250 square ft", "sqft", "en-US", 1250), ("650 sq. feet", "sqft", "en-US", 650), ("650 square feet", "sqft", "en-US", 650), ("65,5 square meters", "sqm", "de-DE", 65.5),
                                         ("65 square metres", "sqm", "en-GB", 65), (650.0, "sqft", "en-US", 650)):
            self.assertEqual(text.area(said, unit, locale), (size, None), said)
        for said in (0, 0.0, "0", "0 sqft"):
            self.assertEqual(text.area(said, "sqft"), (None, None), said)      # exports write 0 for "not known"
        for said in (10**15, 1e15, str(10**15), 20300110090000, -5):
            self.assertIsNone(text.area(said, "sqft")[0], said)

    def test_a_word_in_the_unit_column_does_not_erase_the_unit(self):
        r = manual_entry({"address": "1 Pier St #4B", "unit": "Unit"}, HAND, CITY, NOW).records[0]["observation"]["claims"]
        self.assertEqual(r["unit"], "4B")

    def rows(self, body):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "homes.csv"
            path.write_text("Address,Unit,Rent,Lease,Sqft\n" + body)
            return ExportFile(export(), "2030-01-10").fetch(context(files=[path]))

    def test_from_a_file_to_a_verdict(self):
        found = self.rows("1 Pier St,1,3000,12,650\n1 Pier St,2,3000,1 year,599\n1 Pier St,3,3000,6 months,650\n1 Pier St,4,3000,12-18 months,about 650\n1 Pier St,5,3000,,\n1 Pier St,6,3000,yes,60 sqm\n")
        self.assertEqual([s.split(": ")[1] for s in found.skipped], ["rent.lease_months", "size.area"])       # row 6: neither a number nor a range
        homes, _ = Listings(CITY, SOURCES).merge([], found, export(), NOW)
        result = {l["unit"]: {k: g["result"] for k, g in judge(l, want((12, None), 600))[1].items() if k in ("lease", "size")} for l in homes}
        self.assertEqual(result, {"1": {"lease": True, "size": True}, "2": {"lease": True, "size": False}, "3": {"lease": False, "size": True}, **{n: {"lease": None, "size": None} for n in "456"}})

    def test_a_newer_cell_that_cannot_be_read_retires_the_old_number(self):
        for key, column, first, then in (("lease", "lease", "6", "6 months or longer, ask"), ("size", "sqft", "300", "60 sqm"), ("size", "sqft", "300", "see plan")):
            homes = []
            for day, cell in enumerate((first, then)):
                with tempfile.TemporaryDirectory() as d:
                    path = Path(d) / "homes.csv"
                    path.write_text(f'address,unit,{column}\n1 Pier St,1,"{cell}"\n')
                    found = ExportFile(export(), (NOW + day * DAY).isoformat()).fetch(context(NOW + DAY, files=[path]))
                homes, _ = Listings(CITY, SOURCES).merge(homes, found, export(), NOW + DAY)
                self.assertIs(judge(homes[0], want((12, None), 600), NOW + DAY)[1][key]["result"], False if day == 0 else None, cell)
            self.assertIn(cell, judge(homes[0], want((12, None), 600), NOW + DAY)[1][key]["note"])
            self.assertEqual(len(found.skipped), 0 if text.loose_words(then, lease=key == "lease") else 1)       # still reported when it is not a range or an estimate

    def test_ordinary_ways_to_write_a_lease(self):
        for said, months in (("12", 12), (12, 12), (12.0, 12), ("12.0", 12), ("12-month lease", 12), ("1 year lease", 12), ("18 mths", 18), ("2 yrs", 24), ("12 Monate", 12), ("1 Jahr", 12), ("12 month term", 12), ("12 mos.", 12), ("1 yr.", 12)):
            self.assertEqual(text.lease_months(said), (months, None), said)
        for said in ("0", "-12", "1.5 years", "12.5", True, "120000", "12 weeks", "12 months free", "twelve"):
            self.assertIsNone(text.lease_months(said)[0], said)

    def test_typed_by_hand(self):
        r = manual_entry({"address": "1 Pier St", "unit": "9", "lease": "12 to 18 months", "size": "about 650"}, HAND, CITY, NOW).records[0]["observation"]["claims"]
        self.assertEqual((r["rent.lease_note"], r["size.area_note"]), ("12 to 18 months", "about 650"))
        with self.assertRaises(ValueError):
            manual_entry({"address": "1 Pier St", "lease": "soon"}, HAND, CITY, NOW)


class Asking(unittest.TestCase):
    def test_a_draft_asks_about_what_is_open_and_keeps_the_limit_private(self):
        p = want((18, None), 777, contact__drafts_enabled=True)
        unclear = home((SITE, 0, {"rent__lease_note": "flexible", "size__area": 300}), (FEED, 0, {"size__area": 310}))
        d = Drafts(CITY).write("inquiry", p, unclear, NOW)
        self.assertEqual(d["asks"][:2], ["rent.lease_months", "size.area"])
        self.assertIn("What lease lengths do you offer?", d["body"])
        for private in ("18", "777"):
            self.assertNotIn(private, d["body"])
        clear = home((SITE, 0, {"rent__lease_months": 24, "size__area": 800}))
        self.assertFalse({"rent.lease_months", "size.area"} & set(Drafts(CITY).write("inquiry", p, clear, NOW)["asks"]))
