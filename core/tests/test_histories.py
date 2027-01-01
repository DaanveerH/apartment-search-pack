"""What must stay true of any history of reads, tried on random ones. Each trial merges real reads again, not empty ones."""
import random
import unittest
from datetime import timedelta
from itertools import permutations

from core import Listings
from core.tests.support import CITY, HOUR, NOW, read, record, source

TRIALS = 100
LATE = NOW + timedelta(days=30)
RENT = ("gross", "net_effective", "concession", "required_fees")


class Histories(unittest.TestCase):
    """One home whose unit is always stated, seen by its building's site and by a feed."""

    def setUp(self):
        self.site, self.feed = source(), source("feed", "aggregator", complete=False)
        self.pipe, self.rng = Listings(CITY, [self.site, self.feed]), random.Random(7)

    def histories(self):
        for _ in range(TRIALS):
            reads = []
            for day in range(self.rng.randint(2, 4)):
                src, claims = self.rng.choice((self.site, self.feed)), {"rent__gross": self.rng.choice((3000, 3200))}
                if self.rng.random() < .5:
                    claims["rent__concession"] = "One month free"
                if self.rng.random() < .4:
                    claims["rent__required_fees"] = 50
                reads.append((src, record(src, at=NOW + timedelta(days=day), **claims)))
            yield reads, self.merge(reads), [(s["id"], r["observation"]["claims"]) for s, r in reads]      # the last is for the failure message

    def merge(self, reads, homes=()):
        for src, r in reads:
            homes, _ = self.pipe.merge(homes, read(src, r), src, LATE)
        return homes

    def test_reading_everything_again_changes_nothing(self):
        for reads, homes, said in self.histories():
            self.assertEqual(self.merge(reads, homes), homes, said)

    def test_reading_one_old_file_again_changes_nothing(self):
        for reads, homes, said in self.histories():
            self.assertEqual(self.merge([self.rng.choice(reads)], homes), homes, said)

    def test_the_order_of_import_does_not_change_the_terms(self):
        def shown(homes):
            return [(l["status"], *(l["rent"][k] for k in RENT)) for l in homes]
        for reads, homes, said in self.histories():
            self.assertEqual(shown(self.merge(self.rng.sample(reads, len(reads)))), shown(homes), said)

    def test_an_offer_is_only_shown_with_a_rent_it_was_quoted_with(self):
        for reads, (home,), said in self.histories():
            if home["rent"]["concession"]:
                quoted = {r["observation"]["claims"]["rent.gross"] for _, r in reads if r["observation"]["claims"].get("rent.concession")}
                self.assertIn(home["rent"]["gross"], quoted, said)


class SharedLinkHistories(unittest.TestCase):
    URL = "https://a.example.com/building"

    def test_late_batches_replay_in_any_row_order(self):
        feed = source("feed", "aggregator", complete=False, method="public_feed")
        pipe = Listings(CITY, [feed])
        rng = random.Random(7)
        rents = [(2000, 3000, 4000, 5000), (2100, 3100, 4100, 5000),
                 (2000, 3000, 4000, 5100), (2200, 3100, 4100, 5200)]
        buildings = [("tower", "1 Pier Street")] * 2 + [("annex", "2 Pier Street")] * 2
        for use_ids in (True, False):
            batches = []
            for hour, prices in enumerate(rents):
                rows = []
                for i, (building, address) in enumerate(buildings):
                    r = record(feed, None, NOW + hour * HOUR, building=building if use_ids else None,
                               building__address=address, url=self.URL, rent__gross=prices[i])
                    r["observation"]["id"] += f"-{i}"
                    rows.append(r)
                batches.append(rows)
            # Keep sibling order on first import when both rents change and neither home has a key.
            for order in permutations(range(len(batches))):
                with self.subTest(use_ids=use_ids, order=order):
                    homes = []
                    for i in order:
                        homes, _ = pipe.merge(homes, read(feed, *batches[i], complete=False), feed, LATE)
                    self.assertEqual(tuple(h["rent"]["gross"] for h in homes), rents[-1])
                    for rows in rng.sample(batches, len(batches)):
                        replay = read(feed, *rng.sample(rows, len(rows)), complete=False)
                        self.assertEqual(pipe.merge(homes, replay, feed, LATE), (homes, []))

    def test_a_row_from_another_building_cannot_bring_back_a_gone_home(self):
        portal = source()
        portal["coverage"]["building_ids"] = ["tower", "annex"]
        pipe = Listings(CITY, [portal])

        def row(hour, rent, building="tower", address="1 Pier Street"):
            return record(portal, None, NOW + hour * HOUR, building=building, building__address=address,
                          url=self.URL, rent__gross=rent)

        # Two tower homes share a link with the annex. Only one tower home survives two full checks.
        first = [row(0, 2000), row(0, 3000), row(0, 4000, "annex", "2 Pier Street")]
        for i, r in enumerate(first):
            r["observation"]["id"] += f"-{i}"
        for annex_id in ("annex", None):
            batches = [first] + [[row(hour, rent), row(hour, 4000, annex_id, "2 Pier Street")]
                                 for hour, rent in enumerate((3000, 3000, 2900), 1)]
            for annex_first in (True, False):
                with self.subTest(annex_id=annex_id, annex_first=annex_first):
                    homes = []
                    for i, rows in enumerate(batches):
                        batch = rows[::-1] if i and annex_first else rows
                        homes, _ = pipe.merge(homes, read(portal, *batch), portal, LATE)
                        if i == 2:
                            self.assertEqual(homes[0]["status"], "gone")
                    self.assertEqual([(h["status"], h["rent"]["gross"]) for h in homes],
                                     [("gone", 2000), ("active", 2900), ("active", 4000)])
                    for rows in reversed(batches):
                        self.assertEqual(pipe.merge(homes, read(portal, *reversed(rows)), portal, LATE), (homes, []))


if __name__ == "__main__":
    unittest.main()
