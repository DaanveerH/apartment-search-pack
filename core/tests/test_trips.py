import copy
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from aptsearch import contracts
from core import add_trips, judge, read_trip, read_trip_file, remove_trip, trip_freshness
from core.tests.support import CITY, NOW, one, prefs
from core.trips import MINE, legs_from_text

HOME = one(building__name="Gull Tower")
PREFS = prefs()
CLINIC = PREFS["destinations"][0]
LOOK = {"building_id": "tower", "destination_id": "clinic", "looked_up_on": "2030-01-08",
        "legs": [{"mode": "walk", "minutes": 4}, {"mode": "subway", "line": "2", "minutes": 21}]}


def trip(**changes):
    return read_trip({**LOOK, **changes}, CITY, PREFS, [HOME], NOW)


class OneTrip(unittest.TestCase):
    def test_the_slowest_time_stays_unknown_until_said(self):
        o = trip(waits=3)["option"]
        self.assertEqual((o["door_to_door"], o["worst_basis"], o["evidence"], o["walk_minutes"]), ({"best": None, "typical": 28, "worst": None}, "unknown", "estimated", 4))
        o = trip(worst_minutes=40, worst_basis="missed_connection")["option"]
        self.assertEqual((o["door_to_door"]["worst"], o["worst_basis"]), (40, "missed_connection"))

    def test_what_is_refused(self):
        for changes, words in (({"worst_minutes": 20, "worst_basis": "frequency"}, "less than the usual"), ({"worst_minutes": 40}, "how you know it"), ({"worst_basis": "frequency"}, "how you know it"),
                               ({"worst_minutes": 40, "worst_basis": "a guess"}, "is one of"), ({"building_id": "nowhere"}, "No home"), ({"destination_id": "moon"}, "not one of the places"),
                               ({"looked_up_on": "2030-01-11"}, "future"), ({"looked_up_on": "last week"}, "not a full date"), ({"legs": []}, "each part"), ({"legs": [{"mode": "walk"}]}, "each part"),
                               ({"legs": [{"mode": "tram", "minutes": 5}]}, "not a way to travel in"), ({"legs": [{"mode": "walk", "minutes": -1}]}, "not a number of minutes"),
                               ({"legs": [{"mode": "walk", "minutes": "5"}]}, "not a number of minutes"), ({"legs": [{"mode": "subway", "line": 2, "minutes": 5}]}, "are words"),
                               ({"evidence": "certain"}, "evidence"), ({"depart_at": "8 am"}, ""), ({"secret": 1}, "Unknown field")):
            with self.assertRaises(ValueError, msg=changes) as caught:
                trip(**changes)
            self.assertIn(words, str(caught.exception))


class Keeping(unittest.TestCase):
    def add(self, saved, commutes, *new):
        return add_trips(saved, commutes, new, CITY, PREFS, NOW)

    def test_the_same_way_again_replaces_the_earlier_look(self):
        saved, commutes = self.add([], [], trip())
        self.assertEqual((commutes[0]["provider"]["id"], commutes[0]["provider"]["data_as_of"]), ("looked-up", "2030-01-08"))
        newer = trip(looked_up_on="2030-01-10", legs=[{"mode": "walk", "minutes": 4}, {"mode": "subway", "line": "2", "minutes": 25}])
        saved, commutes = self.add(saved, commutes, newer)
        self.assertEqual((len(saved), commutes[0]["options"][0]["door_to_door"]["typical"]), (1, 29))
        self.assertEqual(self.add(saved, commutes, trip())[0], saved)       # an older look does not undo a newer one
        saved, commutes = self.add(saved, commutes, trip(legs=[{"mode": "bus", "line": "9", "minutes": 30}]))
        self.assertEqual(len(commutes[0]["options"]), 2)

    def test_a_providers_trips_are_kept_apart(self):
        theirs = copy.deepcopy(self.add([], [], trip())[1][0])
        theirs.update(provider={"id": "router", "name": "Router", "data_as_of": "2030-01-01", "attribution": "City data"}, note="Weekday.")
        theirs["options"][0]["id"] = "subway-2"
        before = copy.deepcopy(theirs)
        saved, commutes = self.add([], [theirs], trip())
        self.assertEqual(theirs, before)
        self.assertEqual([o["id"] for o in commutes[0]["options"]], ["subway-2", f"{MINE}subway-2"])
        self.assertEqual((commutes[0]["provider"], commutes[0]["note"]), (before["provider"], "Weekday. Includes trips you looked up."))
        with self.assertRaises(ValueError):
            remove_trip(saved, commutes, "tower", "clinic", "subway-2", CITY, PREFS, NOW)
        self.assertEqual(remove_trip(saved, commutes, "tower", "clinic", f"{MINE}subway-2", CITY, PREFS, NOW), ([], [before]))

    def test_removing_the_last_one_means_not_measured(self):
        saved, commutes = self.add([], [], trip())
        self.assertIs(judge(commutes[0], CLINIC, PREFS, HOME["building"], "2030-02-01")["answer"], None)
        self.assertEqual(remove_trip(saved, commutes, "tower", "clinic", saved[0]["option_id"], CITY, PREFS, NOW), ([], []))

    def test_age(self):
        self.assertEqual(trip_freshness("2030-01-08", NOW, CITY), {"on": "2030-01-08", "days": 2, "stale": False, "text": "Looked up 2 days ago"})
        self.assertTrue(trip_freshness("2030-01-08", NOW + timedelta(days=70), CITY)["stale"])
        self.assertTrue(trip_freshness(None, NOW, CITY)["stale"])


class Files(unittest.TestCase):
    def read(self, text, name="trips.csv"):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / name
            path.write_text(text)
            return read_trip_file(path, CITY, PREFS, [HOME], NOW)

    def test_a_spreadsheet(self):
        trips, problems = self.read("Building,Destination,Legs,Waits,Slowest,Slowest basis,Looked up on\n"
                                    "1 Pier St,Clinic,walk 4 > subway 2 21 > walk 3,2,45,missed connection,2030-01-08\n"
                                    "gull tower,clinic,bike share Pier 6 12 min,,,,1/9/2030\n"
                                    "tower,studio,,,,,\n"
                                    "9 Nowhere Rd,clinic,walk 5,,,,\n"
                                    "tower,clinic,teleport 5,,,,\n"
                                    ",,,,,,\n")
        self.assertEqual([t["option_id"] for t in trips], ["mine-subway-2", "mine-bikeshare-pier-6"])
        self.assertEqual((trips[0]["option"]["door_to_door"], trips[0]["option"]["worst_basis"]), ({"best": None, "typical": 30, "worst": 45}, "missed_connection"))
        self.assertEqual((trips[1]["looked_up_on"], len(problems)), ("2030-01-09", 3))
        self.assertTrue(problems[0].startswith("Row 4") and "teleport" in problems[2])

    def test_small_things_spreadsheets_do(self):
        trips, problems = self.read("building,building_id,destination,legs,slowest,slowest basis,\n"
                                    "tower,,clinic,walk 3.6 > subway 2 14.3 min.,17.9,observed range,\n"
                                    "tower,,clinic,\"bus 9 4,5\",,,\n")
        self.assertEqual(problems, [])
        self.assertEqual([t["option"]["door_to_door"] for t in trips], [{"best": None, "typical": 17.9, "worst": 17.9}, {"best": None, "typical": 4.5, "worst": None}])

    def test_json_in_the_long_form(self):
        self.assertEqual(self.read('{"trips": [{"building_id": "tower", "destination_id": "clinic", "looked_up_on": "2030-01-08", "legs": [{"mode": "ferry", "minutes": [9, 10, 14]}],'
                                   ' "slow_day": {"basis": "missed_connection", "extra": 15}}]}', "trips.json")[0][0]["option"]["door_to_door"], {"best": 9, "typical": 10, "worst": 29})

    def test_parts_of_a_trip_in_words(self):
        self.assertEqual(legs_from_text("Walk 4 min > Ferry East River 14.5"), [{"mode": "walk", "line": None, "minutes": 4}, {"mode": "ferry", "line": "East River", "minutes": 14.5}])
        for bad in ("walk", "4", "walk 4 >", "by magic 4"):
            with self.assertRaises(ValueError):
                legs_from_text(bad)

    def test_two_people_going_to_places_with_one_name(self):
        both = copy.deepcopy(PREFS)
        both["destinations"][1]["label"] = "Clinic"
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "t.csv"
            path.write_text("building,destination,legs\ntower,Clinic,bus 5\ntower,studio,bus 5\n")
            trips, problems = read_trip_file(path, CITY, both, [HOME], NOW)
        self.assertEqual((len(trips), len(problems)), (1, 1))
        self.assertIn("more than one person", problems[0])

    def test_everything_kept_is_a_valid_document(self):
        _, commutes = add_trips([], [], self.read("home,to,trip\ntower:12c,Clinic,walk 5\ntower,Clinic,bus 9\n")[0], CITY, PREFS, NOW)
        self.assertEqual(contracts.check("commute", commutes[0]), [])
