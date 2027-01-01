import copy
import unittest
from datetime import timedelta

from aptsearch import contracts
from core import Listings, Scenes, Shortlist, add_trips, read_trip, unplaced
from core.tests.support import CITY, NOW, example, one, prefs, read, record, source


def rank(listings, preferences=None, commutes=(), decisions=None, now=NOW, **kw):
    return Shortlist(**kw).shortlist(CITY, preferences or prefs(), listings, list(commutes), decisions or {}, now)


def gates(listing, preferences=None, **kw):
    return {g["key"]: g["result"] for g in rank([listing], preferences, **kw)["entries"][0]["gates"]}


class Gates(unittest.TestCase):
    def test_nothing_known_is_never_a_no(self):
        l = one(rent__gross=None)
        found = gates(l, prefs(bedrooms__min=1, areas__exclude=["lantern-hill"]))
        self.assertIsNone(found.pop("commute:clinic"))
        self.assertTrue(found.pop("availability"))
        self.assertEqual(set(found.values()), {None}, found)

    def test_a_failed_check_is_not_a_missing_home(self):
        l = one()
        health = {"tower-site": {"source_id": "tower-site", "status": "error"}}
        entry = rank([l], health=health)["entries"][0]
        gate = entry["gates"][0]
        self.assertTrue(gate["result"])
        self.assertIn("says nothing about the home", gate["note"])

    def test_old_news_becomes_a_question(self):
        self.assertIsNone(gates(one(), now=NOW + timedelta(days=8))["availability"])
        self.assertIs(gates({**one(), "status": "gone"})["availability"], False)

    def test_budget(self):
        listed = prefs(budget__basis="gross")
        self.assertTrue(gates(one(rent__gross=3300), listed)["budget"])
        self.assertIs(gates(one(rent__gross=3301), listed)["budget"], False)
        self.assertIs(gates(one(rent__gross=3280, rent__required_fees=60), listed)["budget"], False)
        self.assertIsNone(gates(one(rent__gross=None, rent__net_effective=3000), listed)["budget"])
        self.assertIs(gates(one(rent__gross=None, rent__net_effective=3400), listed)["budget"], False)
        self.assertIsNone(gates(one(rent__gross=3400, rent__concession="One month free"))["budget"])       # net basis, net not given
        note = rank([one()], listed)["entries"][0]["gates"][1]["note"]
        self.assertIn("required fees not stated", note)

    def test_a_home_over_the_limit_is_marked_unless_the_person_rules_it_out(self):
        l = one(rent__gross=3900, size__bedrooms=1, features__outdoor="private", available_from="2030-02-01")
        clear = {"destinations": [], "budget__basis": "gross"}

        def entry(home=l, **more):
            return rank([home], prefs(**clear, **more))["entries"][0]
        silent = prefs(**clear)
        del silent["budget"]["over_limit"]
        for found in (entry(budget__over_limit="flag"), rank([l], silent)["entries"][0]):       # not saying is the same as flag
            self.assertEqual((found["verdict"], [x["key"] for x in found["over_limits"]]), ("fit", ["budget", "qualify"]))
            self.assertNotIn("budget", {g["key"] for g in found["gates"]})
            self.assertIn("$3,900 a month against a $3,300 limit", found["over_limits"][0]["note"])
        strict = entry(budget__over_limit="rule_out")
        self.assertEqual((strict["verdict"], strict.get("over_limits")), ("miss", None))
        self.assertEqual(strict["score"], found["score"])
        within = entry(one(rent__gross=3300, size__bedrooms=1, features__outdoor="private", available_from="2030-02-01"), budget__over_limit="flag")
        self.assertEqual((within["verdict"], within.get("over_limits")), ("fit", None))
        unknown = entry(one(rent__gross=None, size__bedrooms=1, features__outdoor="private", available_from="2030-02-01"), budget__over_limit="flag")
        self.assertEqual((unknown["verdict"], unknown.get("over_limits")), ("check", None))       # a rent nobody stated is still a question

    def test_a_trip_that_passes_for_want_of_a_limit_says_so(self):
        p = prefs(destinations__0__max_typical_minutes=None, destinations__0__max_worst_case_minutes=None)
        trip = read_trip({"building_id": "tower", "destination_id": "clinic", "legs": [{"mode": "bus", "minutes": 90}]}, CITY, p, [one()], NOW)
        gate = next(g for g in rank([one()], p, add_trips([], [], [trip], CITY, p, NOW)[1])["entries"][0]["gates"] if g["key"] == "commute:clinic")
        self.assertTrue(gate["result"])
        self.assertIn("you set no time limit", gate["note"])

    def test_terms_from_an_earlier_rent_are_questions(self):
        site, later = source(), NOW + timedelta(days=1)

        def moved(new, **terms):
            pipe = Listings(CITY, [site])
            homes, _ = pipe.merge([], read(site, record(site, **terms)), site, NOW)
            return pipe.merge(homes, read(site, record(site, at=later, rent__gross=new)), site, later)[0][0]
        listed = prefs(budget__basis="gross")
        self.assertIsNone(gates(moved(3280, rent__required_fees=60), listed, now=later)["budget"])      # under the limit only if the old fee is gone
        self.assertTrue(gates(moved(3200, rent__required_fees=60), listed, now=later)["budget"])
        self.assertIsNone(gates(moved(3400, rent__concession="One month free"), now=later)["budget"])
        entry = rank([moved(3280, rent__required_fees=60)], listed, now=later)["entries"][0]
        self.assertIn("$60 with an earlier rent", entry["gates"][1]["note"])
        self.assertEqual(entry["monthly_cost"], 3280)

    def test_dates(self):
        for when, want in (("2030-02-01", True), ("2030-03-01", False), ("now", None), ("2030-01-12", None), (None, None)):
            self.assertIs(gates(one(available_from=when))["move_in"], want, when)

    def test_features_and_exclusions(self):
        self.assertIsNone(gates(one())["feature:outdoor"])
        self.assertIs(gates(one(features__outdoor="shared"))["feature:outdoor"], False)
        self.assertNotIn("feature:laundry", gates(one(features__laundry="none")))
        out = prefs(excluded_homes=[{"building_id": "tower", "unit": "#12c", "reason": None}])
        self.assertIs(gates(one(), out)["excluded"], False)
        self.assertTrue(gates(one(unit="9"), out)["excluded"])
        self.assertIsNone(gates(one(unit=None, key="x"), out)["excluded"])
        out["excluded_homes"].append({"building_id": "tower", "unit": None, "reason": None})
        self.assertIs(gates(one(unit=None, key="x"), out)["excluded"], False)

    def test_only_firm_destinations_are_gates(self):
        self.assertNotIn("commute:studio", gates(one()))


class Ranking(unittest.TestCase):
    def test_examples_run_end_to_end(self):
        for name in ("harbor-city", "lindenstadt"):
            city, p, listings, commutes = (example(name, n) for n in ("city", "preferences", "listings", "commutes"))
            now = max(contracts.moment(l["last_checked_at"]) for l in listings)
            before = copy.deepcopy((p, listings, commutes))
            out = Shortlist().shortlist(city, p, listings, commutes, {}, now)
            self.assertEqual(len(out["entries"]), len(listings))
            self.assertEqual((p, listings, commutes), before)
            scene = Scenes(p).build(city, listings, out, commutes, None, listings[0]["building"]["id"], now)
            self.assertTrue(all(b["footprint"] is None for b in scene["buildings"]))

    def test_the_harbor_verdicts_match_the_example(self):
        want = {e["listing_id"]: e["verdict"] for e in example("harbor-city", "shortlist")["entries"]}
        out = rank(example("harbor-city", "listings"), commutes=example("harbor-city", "commutes"))
        self.assertEqual({e["listing_id"]: e["verdict"] for e in out["entries"]}, want)

    def test_an_answer_beats_a_question_beats_a_no(self):
        def points(value):
            entry = rank([one(features__laundry=value)])["entries"][0]
            return next(p["points"] for p in entry["score_parts"] if p["key"] == "features")
        self.assertGreater(points("in_unit"), points(None))
        self.assertGreater(points(None), points("none"))

    def test_hidden_when_asked(self):
        l = {**one(), "status": "unconfirmed"}
        self.assertEqual(rank([l], prefs(show_unconfirmed=False))["entries"], [])
        self.assertEqual(len(rank([l])["entries"]), 1)

    def test_decisions_are_carried(self):
        l = one()
        e = rank([l], decisions={l["id"]: {"interest": "favorite", "note": "Loud street?"}})["entries"][0]
        self.assertEqual((e["interest"], e["note"]), ("favorite", "Loud street?"))
        with self.assertRaises(ValueError):
            rank([l], decisions={l["id"]: {"interest": "love"}})

    def test_zero_weights(self):
        zero = prefs(weights=dict.fromkeys(("cost", "commute", "features", "space", "timing", "area"), 0))
        self.assertEqual(rank([one()], zero)["entries"][0]["score"], 0)


class Scene(unittest.TestCase):
    def test_only_measured_paths_and_known_places_are_drawn(self):
        listings, commutes = example("harbor-city", "listings"), example("harbor-city", "commutes")
        out = rank(listings, commutes=commutes)
        scene = Scenes(prefs()).build(CITY, listings, out, commutes, None, "gull-tower", NOW)
        self.assertEqual([b["building_id"] for b in scene["buildings"] if b["emphasis"] == "focus"], ["gull-tower"])
        self.assertTrue(all(b["height_basis"] == "unknown" for b in scene["buildings"]))
        subway = next(o for o in commutes[0]["options"] if o["id"] == "subway")
        self.assertTrue(all(g["path"] is None for g in subway["legs"]))      # the best trip has no path, so nothing is drawn
        self.assertEqual(scene["routes"], [])

    def test_homes_without_a_location_are_listed_not_placed(self):
        l = one()
        self.assertEqual(unplaced([l]), [l["id"]])
        commutes = [{**c, "building_id": "tower"} for c in example("harbor-city", "commutes")[:1]]
        shapes = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": None, "geometry": None}]}
        scene = Scenes(prefs()).build(CITY, [l], rank([l]), commutes, shapes, "tower", NOW)
        self.assertEqual((scene["buildings"], scene["routes"]), ([], []))
