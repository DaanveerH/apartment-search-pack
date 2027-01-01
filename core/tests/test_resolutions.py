import copy
import json
import unittest
from datetime import timedelta, timezone

from aptsearch import contracts
from core import Drafts, Listings, Shortlist, answers, explain, keep_answer, remove_answer, settle
from core.tests.support import CITY, NOW, read, record
from core.tests.test_firm import DAY, FEED, HAND, SITE, SOURCES, want

SIZE, LEASE = "size.area", "rent.lease_months"
FIRM = want((12, None), 600)


def merge(homes, *reads):
    """reads: (source, day, claims), merged in the order given."""
    for src, day, claims in reads:
        homes, _ = Listings(CITY, SOURCES).merge(homes, read(src, record(src, at=NOW + day * DAY, **claims), complete=False), src, NOW + 90 * DAY)
    return homes


def sizes(*said):
    return [(src, day, {"size__area": n} if isinstance(n, (int, float)) else {"size__area_note": n}) for src, day, n in said]


DISPUTE = sizes((SITE, 0, 640), (FEED, 0, 560))


def settled(home, said=640, field=SIZE, day=1, learned=None, basis="asked", **kw):
    return settle(home, field, said, basis, (NOW + (day if learned is None else learned) * DAY).date().isoformat(), CITY, NOW + day * DAY, **kw)


def judge(home, mine=(), day=1, preferences=FIRM):
    entry = Shortlist(sources=SOURCES).shortlist(CITY, preferences, [home] if isinstance(home, dict) else home, [], {}, NOW + day * DAY, resolutions=mine)["entries"]
    return entry[0] if isinstance(home, dict) else {e["listing_id"]: e for e in entry}


def gate(home, mine=(), key="size", day=1):
    return next(g for g in judge(home, mine, day)["gates"] if g["key"] == key)


def state(home, r, day=2):
    a = answers(home, [r], CITY, NOW + day * DAY)[r["field"]]
    return a["active"], a["reason"]


class Settling(unittest.TestCase):
    def test_an_answer_decides_and_what_sources_said_stays(self):
        [home] = merge([], *DISPUTE)
        before = copy.deepcopy(home)
        self.assertIsNone(gate(home)["result"])
        for said, wanted in ((640, True), (600, True), (599, False)):
            g = gate(home, [settled(home, said)])
            self.assertEqual((g["result"], g["answered_by"]), (wanted, "you"))
            for words in (f"Your answer: {said} sq ft", "You asked the building or agent on 2030-01-11", "Feed said 560 sq ft"):
                self.assertIn(words, g["note"])
        self.assertEqual(home, before)
        self.assertEqual([c["field"] for c in home["conflicts"]], [SIZE])

    def test_without_an_answer_nothing_changes(self):
        [home] = merge([], *DISPUTE)
        self.assertEqual(judge(home), judge(home, ()))
        self.assertNotIn("answered_by", json.dumps(judge(home)))
        other = {**settled(home), "listing_id": "another-home"}
        self.assertEqual(judge(home, [other]), judge(home))

    def test_only_that_home_and_that_field(self):
        homes = merge([], *DISPUTE, (SITE, 0, {"unit": "9", "size__area": 640, "rent__lease_months": 6}), (FEED, 0, {"unit": "9", "size__area": 560, "rent__lease_months": 12}))
        homes = merge(homes, (SITE, 0, {"rent__lease_months": 6}), (FEED, 0, {"rent__lease_months": 12}))
        plain, mine = judge(homes), judge(homes, [settled(homes[0])])
        self.assertEqual(plain[homes[1]["id"]]["gates"], mine[homes[1]["id"]]["gates"])
        changed = [a["key"] for a, b in zip(plain[homes[0]["id"]]["gates"], mine[homes[0]["id"]]["gates"]) if a != b]
        self.assertEqual(changed, ["size"])

    def test_it_moves_the_score_like_a_known_value(self):
        soft = want()
        soft.update(min_area=600)
        [disputed], [clear] = merge([], *sizes((SITE, 0, 500), (FEED, 0, 640))), merge([], *sizes((SITE, 0, 640)))
        self.assertEqual(judge(disputed, [settled(disputed)], preferences=soft)["score"], judge(clear, preferences=soft)["score"])
        self.assertLess(judge(disputed, preferences=soft)["score"], judge(clear, preferences=soft)["score"])

    def test_a_new_answer_replaces_the_old_and_removing_it_asks_again(self):
        [home] = merge([], *DISPUTE)
        mine = keep_answer(keep_answer([], settled(home, 640)), settled(home, 580, day=2))
        self.assertEqual(([r["value"] for r in mine], gate(home, mine, day=2)["result"]), ([580], False))
        self.assertEqual(remove_answer(mine, home["id"], SIZE), [])
        self.assertEqual(gate(home, []), gate(home))
        for id_, field in ((home["id"], LEASE), ("nowhere", SIZE)):
            with self.assertRaises(ValueError):
                remove_answer(mine, id_, field)

    def test_uncertain_input_is_refused(self):
        [home] = merge([], *DISPUTE)
        for said in ("about 640", "600-650", "640+", "~640", "650ish", "up to 640", "", None, "large", "60 sqm", 0, -5, True, 10**9, "2030-01-10", "60 650", "600 650", float("nan"), float("inf")):
            with self.assertRaises(ValueError, msg=said):
                settled(home, said)
        for said in ("12 to 18", "flexible", "month-to-month", "1.5 years", "0", "12.5", 7000):
            with self.assertRaises(ValueError, msg=said):
                settled(home, said, LEASE)
        for change in ({"basis": "guess"}, {"basis": ""}, {"learned": 5}, {"field": "rent.gross"}):
            with self.assertRaises(ValueError, msg=change):
                settled(home, **change)
        for day in ("", "last week", "13/45/2030", "2030-01-10T99:99:99", "2030-01-10T09:00:00Z"):
            with self.assertRaises(ValueError, msg=day):
                settle(home, SIZE, 640, "asked", day, CITY, NOW)
        self.assertEqual([settled(home, x)["value"] for x in ("640", "640 sq ft", 640.5)], [640, 640, 640.5])
        self.assertEqual(settled(home, "1 year", LEASE)["value"], 12)

    def test_anything_open_can_be_settled(self):
        for reads in (sizes((SITE, 0, "about 600")), [(SITE, 0, {})], sizes((SITE, -20, 500))):
            [home] = merge([], *reads)
            self.assertIsNone(gate(home)["result"])
            self.assertTrue(gate(home, [settled(home)])["result"])


class Reopening(unittest.TestCase):
    def test_what_a_source_says_next(self):
        [home] = merge([], *DISPUTE)
        r = settled(home)
        for name, reads, wanted in (("the same claims again", sizes((SITE, 2, 640), (FEED, 3, 560)), (True, None)), ("silence", [(SITE, 2, {}), (FEED, 3, {})], (True, None)),
                                    ("a source comes round", sizes((FEED, 3, 640)), (True, None)), ("a source changes its mind", sizes((FEED, 3, 600)), (False, "source")),
                                    ("a source turns vague", sizes((SITE, 3, "about 640")), (False, "source")), ("someone new disagrees", sizes((HAND, 3, 700)), (False, "source")),
                                    ("someone new agrees", sizes((HAND, 3, 640)), (True, None))):
            [later] = merge([home], *reads)
            self.assertEqual(state(later, r, 4), wanted, name)
            self.assertIs(gate(later, [r], day=4)["result"], True if wanted[0] else None, name)

    def test_an_open_answer_never_yields_to_a_source(self):
        """Every source now agrees on 560, but the person said 640. That is a question for the person, not a no."""
        [home] = merge([], *DISPUTE)
        r = settled(home)
        [later] = merge([home], *sizes((SITE, 3, 560), (FEED, 3, 560)))
        self.assertIs(gate(later, day=4)["result"], False)
        g = gate(later, [r], day=4)
        self.assertEqual((g["result"], "answered_by" in g), (None, False))
        self.assertIn("Your answer of 640 sq ft from 2030-01-11 no longer settles this: Tower Site said 560 sq ft on 2030-01-13", g["note"])
        self.assertIs(gate(later, [settled(later, 560, day=4)], day=4)["result"], False)       # the person can settle it anew

    def test_changing_back_does_not_revive_it(self):
        [home] = merge([], *DISPUTE)
        r = settled(home)
        [later] = merge([home], *sizes((FEED, 3, 700), (FEED, 4, 560)))
        self.assertEqual(state(later, r, 5), (False, "source"))
        [home] = merge([], *sizes((FEED, -3, 500), (FEED, 0, 560), (SITE, 0, 640)))      # 500 was seen, but as something the feed no longer said
        self.assertEqual(state(merge([home], *sizes((FEED, 3, 500)))[0], settled(home), 4), (False, "source"))

    def test_a_word_not_seen_when_settling_counts_whenever_it_turns_up(self):
        """Learned on day 2, settled on day 5. The feed had last been read on day 1, so what it said on day 3 is news."""
        [home] = merge([], *sizes((FEED, 0, 700), (FEED, 1, 560), (SITE, 1, 640)))
        r = settled(home, day=5, learned=2)
        for name, reads, wanted in (("back to an earlier claim", sizes((FEED, 3, 700)), False), ("at the very moment of settling", sizes((FEED, 5, 700)), False), ("the claim they weighed", sizes((FEED, 3, 560)), True),
                                    ("before the day it was learned", sizes((FEED, 1.5, 700)), True), ("agreed for a while, then went back", sizes((FEED, 6, 640), (FEED, 7, 560)), False)):
            for order in (reads, reads[::-1]):
                self.assertIs(state(merge([home], *order)[0], r, 8)[0], wanted, name)

    def test_a_rent_that_moved_and_moved_back(self):
        [home] = merge([], (FEED, 0, {"rent__lease_months": 6}))
        r = settled(home, 12, LEASE, day=5, learned=1)
        spike = lambda src: [(src, 3, {"rent__gross": 3200}), (src, 4, {})]
        self.assertEqual(state(merge([home], *spike(FEED))[0], r, 6), (False, "rent"))        # imported late, but after the day it was learned
        self.assertEqual(state(merge([home], (SITE, 2, {}), *spike(SITE))[0], r, 6), (False, "rent"))       # the building's own site has taken over the shown rent
        [bare] = merge([], (SITE, 0, {"rent__gross": None, "rent__lease_months": 6}))
        r2 = settled(bare, 12, LEASE)
        first = (SITE, 2, {"rent__gross": 3000})
        self.assertEqual(state(merge([bare], first)[0], r2, 4), (True, None))       # a rent becoming known is not a rent changing
        self.assertEqual(state(merge([bare], first, (SITE, 3, {"rent__gross": 4500}))[0], r2, 4), (False, "rent"))
        self.assertEqual(state(merge([home], (FEED, 0.5, {"rent__gross": 3200}), (FEED, 0.7, {}))[0], r, 6), (True, None))       # over before the day it was learned

    def test_the_order_of_import_does_not_matter(self):
        [home] = merge([], *DISPUTE)
        r = settled(home, day=5, learned=3)
        for name, late, wanted in (("older than the answer", sizes((HAND, 1, 700)), True), ("the day it was learned", sizes((HAND, 3, 700)), False), ("after it was learned", sizes((HAND, 4, 700)), False),
                                   ("an old word the source has since replaced", sizes((SITE, -4, 700)), True)):
            self.assertIs(state(merge([home], *late)[0], r, 6)[0], wanted, name)
        news = sizes((SITE, 6, 640), (FEED, 7, 600), (FEED, 8, 560))
        found = {json.dumps(state(merge([home], *order)[0], r, 9)) for order in (news, news[::-1], [news[1], news[0], news[2]], [news[2], news[0], news[1]])}
        self.assertEqual(found, {json.dumps((False, "source"))})

    def test_a_second_file_with_the_same_date_is_new(self):
        [home] = merge([], *sizes((HAND, 0, "600 to 700")))
        r = settled(home, day=0.5, learned=0)
        corrected = record(HAND, at=NOW, size__area=560)
        corrected["observation"]["id"] += "-corrected"       # a real import makes the id from what the row says
        [later], _ = Listings(CITY, SOURCES).merge([home], read(HAND, corrected, complete=False), HAND, NOW + DAY)
        self.assertEqual(state(later, r, 1), (False, "source"))

    def test_reading_the_same_files_again_changes_nothing(self):
        reads = [*DISPUTE, *sizes((SITE, 1, 640), (FEED, 1, 560))]
        [home] = merge([], *reads)
        r = settled(home, day=1)
        [again] = merge([home], *reads, *reads[::-1])
        self.assertEqual((state(home, r), state(again, r)), ((True, None), (True, None)))
        self.assertEqual(json.loads(json.dumps(r)), r)

    def test_a_lease_goes_with_its_rent_and_does_not_keep_forever(self):
        [home] = merge([], (SITE, 0, {"rent__lease_months": 6}), (FEED, 0, {"rent__lease_months": 12}))
        r = settled(home, 12, LEASE)
        self.assertTrue(gate(home, [r], "lease")["result"])
        for name, reads, wanted in (("new rent", [(SITE, 2, {"rent__gross": 3200})], (False, "rent")), ("and back", [(SITE, 2, {"rent__gross": 3200}), (SITE, 3, {})], (False, "rent")),
                                    ("same rent", [(SITE, 2, {})], (True, None)), ("another source's rent", [(FEED, 2, {"rent__gross": 3100})], (True, None))):
            self.assertEqual(state(merge([home], *reads)[0], r, 4), wanted, name)
        self.assertEqual((state(home, r, 31), state(home, r, 32)), ((True, None), (False, "age")))
        self.assertIn("more than 30 days old", gate(home, [r], "lease", 32)["note"])
        [home] = merge([], *DISPUTE)
        [later] = merge([home], (SITE, 2, {"rent__gross": 3200}))
        self.assertEqual(state(later, settled(home), 80), (True, None))       # a size does neither


class Around(unittest.TestCase):
    def test_drafts_stop_asking_ask_again_and_tell_nothing(self):
        [home] = merge([], *DISPUTE)
        p = want(None, 600, contact__drafts_enabled=True)
        r = settled(home, note="Zebulon at the desk said so")
        ask = lambda home, mine, day: Drafts(CITY).write("inquiry", p, home, NOW + day * DAY, resolutions=mine)
        self.assertIn(SIZE, ask(home, [], 1)["asks"])
        self.assertNotIn(SIZE, ask(home, [r], 1)["asks"])
        [later] = merge([home], *sizes((SITE, 3, 560), (FEED, 3, 560)))
        self.assertNotIn(SIZE, ask(later, [], 4)["asks"])
        self.assertIn(SIZE, ask(later, [r], 4)["asks"])
        for mine in ([], [r]):
            self.assertNotRegex(json.dumps(ask(home, mine, 1)), "Zebulon|640|settled")

    def test_the_contract(self):
        [home] = merge([], *DISPUTE)
        r = settled(home)
        for change, says in (({"value": 0}, "value"), ({"value": float("nan")}, "value"), ({"value": float("inf")}, "value"), ({"value": 10**12}, "too large"), ({"field": LEASE, "value": 12.5}, "whole number"), ({"learned_on": "2030-02-01"}, "after decided_at"), ({"basis": "guess"}, "basis"),
                             ({"evidence": [*r["evidence"], r["evidence"][0]]}, "twice"), ({"evidence": [{**e, "latest": False} for e in r["evidence"]]}, "exactly one latest")):
            self.assertTrue(any(says in p for p in contracts.check("resolution", {**r, **change})), says)

    def test_dates_are_the_citys(self):
        [home] = merge([], *DISPUTE)
        late = record(HAND, at=(NOW + 5 * DAY).replace(hour=23).astimezone(timezone.utc), size__area=700)       # already the next day in UTC
        [later], _ = Listings(CITY, SOURCES).merge([home], read(HAND, late, complete=False), HAND, NOW + 9 * DAY)
        for note in (gate(later, [settled(home)], day=8)["note"], gate(later, day=8)["note"]):
            self.assertIn("2030-01-15", note)
            self.assertNotIn("2030-01-16", note)

    def test_the_words(self):
        [home] = merge([], *sizes((SITE, 0, "about 600")))
        a = answers(home, [settled(home, basis="seen")], CITY, NOW + DAY)[SIZE]
        self.assertEqual(explain(a, "sqft", lambda id_: "The site"), "Your answer: 640 sq ft. You checked it yourself on 2030-01-11. Before that, The site said “about 600”")


if __name__ == "__main__":
    unittest.main()
