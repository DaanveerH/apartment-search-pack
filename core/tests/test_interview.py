import copy
import unittest

from aptsearch import contracts
from core import Incomplete, remaining, script_for, to_preferences
from core.commute import accepted_modes
from core.tests.support import CITY, NOW, SAMPLE, example

SCRIPT = script_for(CITY)


def answers(**commute):
    out = contracts.read(SAMPLE / "answers.json")
    out["commute"][0].update(commute)
    return out


class Interview(unittest.TestCase):
    def test_the_sample_becomes_preferences(self):
        p = to_preferences(SCRIPT, answers(), CITY, NOW)
        clinic = p["destinations"][0]
        self.assertEqual((clinic["max_typical_minutes"], clinic["max_worst_case_minutes"], clinic["arrive_by"], clinic["person_id"]), (35, 50, "07:30", "ada"))
        self.assertEqual(clinic["allowed_modes"], ["bikeshare", "bike", "subway", "bus", "ferry"])
        self.assertTrue(clinic["allow_mixed"])
        self.assertEqual(p["destinations"][1]["location"], CITY["landmarks"][0]["location"])
        self.assertEqual((p["budget"]["hard_max"], p["budget"]["over_limit"]), (3300, "flag"))
        self.assertIn("budget.over_limit", {a["field"] for a in p["assumptions"]})

    def test_every_skipped_question_is_in_the_assumptions(self):
        least = {"budget": {"hard-max": 3000}, "commute": [{"label": "Work", "place": "clocktower", "typical": 30, "modes": ["walk"], "strength": "must"}]}
        p = to_preferences(SCRIPT, least, CITY, NOW)
        fields = {a["field"] for a in p["assumptions"]}
        for s in SCRIPT["sections"]:
            for q in s["questions"]:
                if s["repeat_for"] is None and q["id"] != "hard-max":
                    self.assertIn(q["writes"], fields)
                elif s["repeat_for"] == "destinations" and not q["required"]:
                    self.assertIn(f"destinations.work.{q['writes']}", fields)
        self.assertFalse(p["contact"]["drafts_enabled"])
        self.assertIsNone(p["destinations"][0]["max_worst_case_minutes"])

    def test_the_longest_commute_and_the_modes_are_asked_for(self):
        got = answers()
        del got["commute"][0]["typical"], got["commute"][0]["modes"]
        self.assertEqual([p["question"] for p in remaining(SCRIPT, got, CITY)], ["typical", "modes"])
        with self.assertRaises(Incomplete):
            to_preferences(SCRIPT, got, CITY, NOW)

    def test_answers_that_cannot_be_read_are_not_dropped(self):
        for bad in ({"typical": "soon"}, {"place": "221 Unknown Road"}, {"place": "51.5, 0.1"}, {"modes": ["teleport"]}, {"arrive": "8"}, {"arrive": "25:00"}, {"arrive": "13:00 am"}, {"mixed": "maybe"},
                    {"modes": []}, {"modes": " , "}, {"modes": {"walk": False}}, {"modes": 5}, {"typical": "2 months"}, {"typical": 10 ** 400}, {"typical": -5}):
            found = remaining(SCRIPT, answers(**bad), CITY)
            self.assertEqual([p["question"] for p in found], list(bad), bad)

    def test_limits_that_contradict_are_refused(self):
        twice = answers()
        twice["wants"].append(twice["wants"][0])
        for got in (answers(typical=60, worst=50), answers(typical=0), twice):
            self.assertTrue(remaining(SCRIPT, got, CITY))
            with self.assertRaises(Incomplete):
                to_preferences(SCRIPT, got, CITY, NOW)

    def test_the_same_name_twice(self):
        got = answers(who="Ada")
        got["people"] = [{"label": "Ada"}, {"label": "Ada"}, {"label": "Ada 2"}]
        got["commute"][1].update(label="Clinic", who="Nobody")
        p = to_preferences(SCRIPT, got, CITY, NOW)
        self.assertEqual(len({x["id"] for x in p["people"]}), 3)
        self.assertEqual([d["id"] for d in p["destinations"]], ["clinic", "clinic-2"])
        notes = {a["field"]: a["note"] for a in p["assumptions"]}
        self.assertIn("More than one person is called Ada", notes["destinations.clinic.person_id"])
        self.assertIn("Nobody here is called Nobody", notes["destinations.clinic-2.person_id"])

    def test_unknown_questions_are_refused(self):
        for bad in (answers(income=1), None, [], {"commute": "work"}, {"commute": ["work"]}):
            with self.assertRaises(ValueError):
                to_preferences(SCRIPT, bad, CITY, NOW)

    def test_choices_follow_the_city(self):
        script = script_for(example("lindenstadt", "city"))
        commute = next(s for s in script["sections"] if s["id"] == "commute")
        modes = [c["value"] for q in commute["questions"] if q["id"] == "modes" for c in q["choices"]]
        self.assertTrue(set(modes) - {"transit", "ebike"} <= set(example("lindenstadt", "city")["travel_modes"]))
        bare = {**CITY, "neighborhoods": []}
        self.assertNotIn("areas", [s["id"] for s in script_for(bare)["sections"]])

    def test_the_foundation_script_works_too(self):
        got = {"budget": {"hard-max": 3300}, "commute": [{"place": "clocktower", "modes": ["walk"], "strength": "must"}], "wants": [{"feature": "pets", "firm": "must"}]}
        p = to_preferences(example("harbor-city", "interview"), got, CITY, NOW)
        self.assertEqual((p["destinations"][0]["label"], p["wants"][0]["accept"]), ("Place 1", ["allowed", "limited"]))

    def test_answers_are_left_alone(self):
        got = answers()
        before = copy.deepcopy(got)
        to_preferences(SCRIPT, got, CITY, NOW)
        self.assertEqual(got, before)


class EBikes(unittest.TestCase):
    def modes(self, picked):
        p = to_preferences(SCRIPT, answers(modes=picked), CITY, NOW)
        return accepted_modes(p["destinations"][0], p)

    def test_an_ebike_is_not_a_bike(self):
        self.assertEqual(self.modes(["ebike"]), {"ebike"})
        self.assertEqual(self.modes(["bike"]), {"bike"})
        self.assertEqual(self.modes(["bike", "ebike"]), {"bike", "ebike"})
