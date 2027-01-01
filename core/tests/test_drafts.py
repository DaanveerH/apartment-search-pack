import unittest
from datetime import timedelta

from core import Drafts, changed_since, discard, due_follow_ups, mark_ready, mark_sent
from core.tests.support import CITY, NOW, example, one, prefs

HOME = next(l for l in example("harbor-city", "listings") if l["id"] == "gull-tower-12c")
PREFS = prefs()
WRITE = Drafts(CITY).write


class Drafting(unittest.TestCase):
    def test_off_means_off(self):
        off = prefs(contact__drafts_enabled=False)
        for kind in ("inquiry", "tour_request", "decline"):
            with self.assertRaises(PermissionError):
                WRITE(kind, off, HOME, NOW)
        sent = mark_sent(WRITE("inquiry", PREFS, HOME, NOW), PREFS, CITY, NOW)
        self.assertEqual(due_follow_ups([sent], [HOME], off, CITY, NOW + timedelta(days=9)), [])

    def test_it_states_facts_with_sources_and_asks_the_rest(self):
        d = WRITE("inquiry", PREFS, HOME, NOW)
        self.assertEqual((d["status"], d["marked_sent_at"], d["channel"]), ("draft", None, "email"))
        for f in d["facts_used"]:
            self.assertEqual(HOME["field_sources"][f["field"]], f["observation_id"])
        self.assertTrue({"rent.gross", "rent.net_effective", "available_from"} <= {f["field"] for f in d["facts_used"]})
        bare = WRITE("inquiry", PREFS, one(), NOW)
        self.assertIn("features.outdoor", bare["asks"])
        self.assertIn("rent.required_fees", bare["asks"])
        self.assertEqual((bare["to"], bare["channel"]), (None, "web_form"))

    def test_private_things_stay_private(self):
        p = prefs(destinations__0__label="Secret Clinic", people__1__label="Zebulon", excluded_homes=[{"building_id": "x", "unit": None, "reason": "awful landlord"}])
        for kind in ("inquiry", "tour_request", "decline"):
            body = WRITE(kind, p, HOME, NOW)["body"].lower()
            for word in ("secret", "clinic", "zebulon", "3,300", "3300", "3,800", "2,900", "budget", "income", "commute", "awful", "january 15"):
                self.assertNotIn(word, body)

    def test_visit_times_come_from_the_person(self):
        self.assertIn("When could I come and see it?", WRITE("tour_request", PREFS, HOME, NOW)["body"])
        self.assertIn("I could come Friday at 5 or Saturday", WRITE("tour_request", PREFS, HOME, NOW, times=["Friday at 5", "Saturday"])["body"])
        self.assertIn("I could come Saturday.", WRITE("tour_request", PREFS, HOME, NOW, times="Saturday")["body"])

    def test_ended_homes_get_no_questions(self):
        gone = {**HOME, "status": "gone"}
        with self.assertRaises(ValueError):
            WRITE("inquiry", PREFS, gone, NOW)
        WRITE("decline", PREFS, gone, NOW)

    def test_a_ready_message_must_still_be_true(self):
        d = WRITE("inquiry", PREFS, HOME, NOW)
        self.assertEqual(mark_ready(d, HOME)["status"], "ready")
        moved = {**HOME, "field_sources": {**HOME["field_sources"], "rent.gross": "gull-12c-0107"}}
        self.assertEqual(changed_since(d, moved), ["rent.gross"])
        with self.assertRaises(ValueError):
            mark_ready(d, moved)

    def test_nothing_here_sends(self):
        import core.drafts
        self.assertFalse([n for n in dir(core.drafts) + dir(Drafts) if n.startswith(("send", "deliver", "post"))])


class FollowingUp(unittest.TestCase):
    def setUp(self):
        self.sent = mark_sent(WRITE("inquiry", PREFS, HOME, NOW), PREFS, CITY, NOW + timedelta(hours=1))

    def due(self, days=3, drafts=(), home=HOME):
        return due_follow_ups([self.sent, *drafts], [home], PREFS, CITY, NOW + timedelta(days=days))

    def test_due_after_the_days_the_person_chose(self):
        self.assertEqual(self.sent["follow_up_on"], "2030-01-13")
        self.assertEqual((self.due(2), self.due(3)), ([], [self.sent]))
        self.assertIsNone(mark_sent(WRITE("inquiry", PREFS, HOME, NOW), prefs(contact__follow_up_after_days=None), CITY, NOW)["follow_up_on"])

    def test_not_twice_and_not_for_a_home_that_is_gone(self):
        follow = WRITE("follow_up", PREFS, HOME, NOW + timedelta(days=3), follows=self.sent)
        self.assertEqual(follow["follows"], self.sent["id"])
        self.assertIn("I wrote on January 10", follow["body"])
        self.assertEqual(self.due(drafts=[follow]), [])
        self.assertEqual(self.due(drafts=[discard(follow)]), [self.sent])
        self.assertEqual(self.due(home={**HOME, "status": "gone"}), [])

    def test_only_follows_what_was_sent(self):
        said_no = mark_sent(WRITE("decline", PREFS, HOME, NOW), PREFS, CITY, NOW)
        for earlier in (None, said_no, WRITE("inquiry", PREFS, HOME, NOW), {**self.sent, "listing_id": "other"}):
            with self.assertRaises(ValueError):
                WRITE("follow_up", PREFS, HOME, NOW, follows=earlier)

    def test_sent_times_must_make_sense(self):
        d = WRITE("inquiry", PREFS, HOME, NOW)
        for at in (NOW - timedelta(days=1), NOW + timedelta(days=1)):
            with self.assertRaises(ValueError):
                mark_sent(d, PREFS, CITY, NOW, at)
        with self.assertRaises(ValueError):
            discard(self.sent)
