import copy
import unittest

from aptsearch import contracts
from core import LookedUpTrips, describe, judge, make_commute, make_option
from core.tests.support import CITY, NOW, SAMPLE, prefs

DAY = "2030-01-15"
HOME = {"id": "tower", "location": {"lat": 0.012, "lng": -30.004}}       # about 3.5 km from the clinic
NEAR = {"id": "tower", "location": {"lat": 0.0299, "lng": -30.03}}
PROVIDER = {"id": "test", "name": "Test", "data_as_of": None, "attribution": None}
CLOSED = {"id": "pier", "effect": "closed", "from": "2030-01-20", "until": None, "text": "North Pier is closed.", "url": None}


def trip(mode, *triple, **kw):
    return make_option([{"mode": mode, "minutes": list(triple) if len(triple) == 3 else triple[0]}], "scheduled", **kw)


def ask(options, building=HOME, day=DAY, assume=(), **destination):
    p = prefs()
    p["assumptions"] += [{"field": f"destinations.clinic.allowed_modes.{a}", "note": "x"} for a in assume]
    d = {**p["destinations"][0], **destination}
    doc = None if options is None else make_commute(CITY, "tower", d, options, PROVIDER, NOW)
    return judge(doc, d, p, building, day)


class Options(unittest.TestCase):
    def test_a_single_number_leaves_the_slowest_time_unknown(self):
        o = trip("subway", 20)
        self.assertEqual((o["door_to_door"], o["worst_basis"]), ({"best": None, "typical": 20, "worst": None}, "unknown"))
        self.assertIn("slowest not known", describe(o))

    def test_one_leg_without_a_slowest_time_makes_the_trip_unknown(self):
        o = make_option([{"mode": "walk", "minutes": [3, 4, 5]}, {"mode": "bus", "minutes": 20}], "scheduled")
        self.assertIsNone(o["door_to_door"]["worst"])

    def test_slow_days_add_up_and_say_why(self):
        t = LookedUpTrips(contracts.read(SAMPLE / "trips.json"), NOW)
        o = t.compare(CITY, {"id": "1-pier-st"}, prefs()["destinations"][0])["options"][0]
        self.assertEqual(o["door_to_door"], {"best": 20, "typical": 24, "worst": 48})
        self.assertEqual((o["worst_basis"], o["transfers"], o["walk_minutes"], o["id"]), ("missed_connection", 1, 3, "bikeshare-ferry-harbor-line"))
        self.assertIn("bike share and ferry Harbor Line: usually 24 min, up to 48 (one missed connection)", describe(o))

    def test_ranges_nobody_explained_count_as_assumed(self):
        self.assertEqual(trip("bus", 10, 12, 20)["worst_basis"], "assumed_buffer")

    def test_trips_nobody_looked_up_are_not_invented(self):
        self.assertIsNone(LookedUpTrips([], NOW).compare(CITY, HOME, prefs()["destinations"][0]))

    def test_nonsense_is_refused(self):
        for bad in ([20, 10, 30], [1, 2, 1], -5, True, "ten", {"best": 1}, 5000):
            with self.assertRaises(ValueError):
                make_option([{"mode": "bus", "minutes": bad}], "scheduled")
        for legs, kw in (([], {}), ([{"mode": "jetpack", "minutes": 1}], {}), ([{"mode": "bus", "minutes": 9}], {"slow_day": {"basis": "frequency"}})):
            with self.assertRaises(ValueError):
                make_option(legs, "scheduled", **kw)


class Judging(unittest.TestCase):
    """The clinic allows subway, bus, ferry and bike share, mixed, 35 min usually and 50 at worst."""

    def test_not_measured_is_a_question(self):
        found = ask(None)
        self.assertEqual((found["answer"], found["note"]), (None, "Not measured"))
        self.assertIsNone(ask([])["answer"])

    def test_within_both_limits(self):
        self.assertTrue(ask([trip("subway", 28, 31, 45)])["answer"])

    def test_an_unknown_slowest_time_cannot_pass_a_slowest_limit(self):
        self.assertIsNone(ask([trip("subway", 31)])["answer"])
        self.assertTrue(ask([trip("subway", 31)], max_worst_case_minutes=None)["answer"])

    def test_a_slow_way_says_nothing_about_ways_not_measured(self):
        found = ask([trip("subway", 40, 48, 70)])
        self.assertEqual((found["answer"], found["not_measured"]), (None, ["bikeshare"]))
        self.assertIn("over your 35 min limit", found["note"])
        self.assertIs(ask([trip("subway", 40, 48, 70), trip("bikeshare", 36, 40, 60)])["answer"], False)

    def test_a_walk_the_person_would_not_take_is_not_a_no(self):
        self.assertIsNone(ask([trip("walk", 68)])["answer"])

    def test_a_mixed_trip_does_not_stand_for_its_parts(self):
        mixed = make_option([{"mode": "bikeshare", "minutes": 20}, {"mode": "ferry", "minutes": 30}], "scheduled")
        self.assertEqual(ask([mixed])["not_measured"], ["bikeshare", "transit"])

    def test_mixed_trips_only_when_wanted(self):
        mixed = make_option([{"mode": "bikeshare", "minutes": [4, 5, 7]}, {"mode": "ferry", "minutes": [9, 11, 14]}], "scheduled")
        self.assertTrue(ask([mixed])["answer"])
        self.assertIsNone(ask([mixed], allow_mixed=False)["option"])

    def test_the_straight_line_can_only_rule_out(self):
        self.assertIs(ask(None, allowed_modes=["walk"], max_typical_minutes=20)["answer"], False)
        self.assertIsNone(ask(None, allowed_modes=["walk"], max_typical_minutes=20, building=NEAR)["answer"])
        self.assertIsNone(ask(None, allowed_modes=["walk"], max_typical_minutes=20, building={"id": "tower", "location": None})["answer"])
        self.assertIsNone(ask(None, allowed_modes=["walk", "bus"], max_typical_minutes=20)["answer"])

    def test_closures_and_delays(self):
        ferry = trip("ferry", 20, 24, 30, disruptions=[CLOSED])
        self.assertTrue(ask([ferry], day="2030-01-15")["answer"])
        found = ask([ferry], day="2030-02-15")
        self.assertIsNone(found["answer"])      # bike share has not been measured
        self.assertIn("closed: North Pier is closed", found["note"])
        # One closed ferry says nothing about the other lines, so this stays open too.
        self.assertIsNone(ask([ferry], day="2030-02-15", allowed_modes=["ferry"])["answer"])
        slow = trip("ferry", 20, 24, 30, disruptions=[{**CLOSED, "effect": "delays"}])
        self.assertIsNone(ask([slow], day="2030-02-15")["answer"])

    def test_ebike_trips_need_an_ebike_yes(self):
        fast = make_option([{"mode": "ebike", "minutes": [10, 12, 15]}], "measured")
        self.assertEqual((fast["id"], fast["legs"][0]["mode"], fast["legs"][0]["line"]), ("ebike", "bike", "e-bike"))
        slow = trip("bike", 20, 24, 30)
        both = ["bike"]
        self.assertIsNone(ask([fast], allowed_modes=both)["answer"])
        self.assertTrue(ask([fast], allowed_modes=both, assume=["ebike"])["answer"])
        self.assertTrue(ask([slow], allowed_modes=both, assume=["ebike"])["answer"])
        self.assertIsNone(ask([slow], allowed_modes=both, assume=["ebike_only"])["answer"])

    def test_a_different_arrival_time_is_mentioned(self):
        p = prefs()
        d = p["destinations"][0]
        doc = make_commute(CITY, "tower", d, [trip("subway", 28, 31, 45)], PROVIDER, NOW)
        self.assertIn("worked out for 07:30, not 09:00", judge(doc, {**d, "arrive_by": "09:00"}, p, HOME, DAY)["note"])

    def test_judging_changes_nothing(self):
        p = prefs()
        doc = make_commute(CITY, "tower", p["destinations"][0], [trip("subway", 31)], PROVIDER, NOW)
        before = copy.deepcopy((doc, p))
        judge(doc, p["destinations"][0], p, HOME, DAY)
        self.assertEqual((doc, p), before)
