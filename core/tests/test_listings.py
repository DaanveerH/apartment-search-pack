import copy
import itertools
import tempfile
import unittest
from datetime import timedelta, timezone
from pathlib import Path

from aptsearch import contracts
from aptsearch.ports import Blocked, NeedsSetup, SourceError
from core import Drafts, ExportFile, Listings, Shortlist, answers, check_source, field_provenance, freshness, lapsed_terms, manual_entry, provisional, settle, stated, user_source
from core.listings import _reads
from core.tests.support import CITY, HOUR, NOW, SAMPLE, Adapter, context, example, export, one, prefs, read, record, source


class Merging(unittest.TestCase):
    def setUp(self):
        self.site, self.feed = source(), source("feed", "aggregator", complete=False, method="public_feed")
        self.typed = user_source("typed-in", "Added by hand", CITY, "manual_entry")
        self.pipe = Listings(CITY, [self.site, self.feed, self.typed])

    def merge(self, listings, src, *records, now=NOW, **kw):
        return self.pipe.merge(listings, read(src, *records, **kw), src, now)

    def test_merging_twice_changes_nothing(self):
        r = [record(self.site, "1A"), record(self.site, "2B")]
        first, changes = self.merge([], self.site, *r)
        again, none = self.merge(first, self.site, *r)
        self.assertEqual(first, again)
        self.assertEqual((len(changes), none), (2, []))

    def test_inputs_are_left_alone(self):
        first, _ = self.merge([], self.site, record(self.site))
        before = copy.deepcopy(first)
        self.merge(first, self.site, record(self.site, at=NOW + HOUR, rent__gross=2800), now=NOW + HOUR)
        self.assertEqual(first, before)

    def test_one_unit_however_it_is_written(self):
        out, _ = self.merge([], self.site, record(self.site, "Apt 4B"))
        out, _ = self.merge(out, self.feed, record(self.feed, "#4b", building=None, building__address="1 Pier St"))
        self.assertEqual(len(out), 1)
        out, _ = self.merge(out, self.feed, record(self.feed, "4C", building=None))
        self.assertEqual(len(out), 2)

    def test_unknown_units_are_not_joined_to_known_ones(self):
        out, _ = self.merge([], self.site, record(self.site, "4B", url="https://a.example.com/tower"))
        out, _ = self.merge(out, self.feed, record(self.feed, None, key="k1", url="https://a.example.com/tower"))
        self.assertEqual(len(out), 2)
        self.assertTrue(any("unit number is not known" in f["text"] for f in out[1]["flags"]))
        out, _ = self.merge(out, self.feed, record(self.feed, "7", key="k1", at=NOW + HOUR), now=NOW + HOUR)
        self.assertEqual((len(out), out[1]["unit"]), (2, "7"))

    def test_a_home_with_no_unit_key_or_link_is_still_itself(self):
        out, _ = self.merge([], self.feed, record(self.feed, None))
        self.assertEqual(self.merge(out, self.feed, record(self.feed, None)), (out, []))
        self.assertEqual(len(self.merge(out, self.feed, record(self.feed, None, at=NOW + HOUR), now=NOW + HOUR)[0]), 1)

    def test_homes_with_no_unit_keep_to_their_own_key(self):
        at = lambda n: NOW + n * 24 * HOUR
        row = lambda n, key, unit=None, rent=3000: record(self.feed, unit, at=at(n), key=key, rent__gross=rent)
        out, _ = self.merge([], self.feed, row(0, "k1"), row(0, "k2"))
        out, _ = self.merge(out, self.feed, row(1, "k2"), row(1, "k1"), now=at(1))
        self.assertEqual([{o["source_key"] for o in l["observations"]} for l in out], [{"k1"}, {"k2"}])
        out, _ = self.merge(out, self.feed, row(2, "k2", "4B"), now=at(2))
        self.assertEqual([(l["unit"], {o["source_key"] for o in l["observations"]}) for l in out], [(None, {"k1"}), ("4B", {"k2"})])

    def test_an_old_row_read_again_finds_its_own_home(self):
        at = lambda n: NOW + n * 24 * HOUR
        for url in (None, "https://a.example.com/building"):
            def rows(n, *rents):
                out = [record(self.feed, None, at=at(n), url=url, rent__gross=r) for r in rents]
                for i, r in enumerate(out):
                    r["observation"]["id"] += f"-{i}"
                return out
            homes = []
            for n, rents in enumerate(((2000, 3000), (2000, 3000), (2100, 3100) if url else (2000, 3000))):
                homes, _ = self.merge(homes, self.feed, *rows(n, *rents), now=at(3))
            self.assertEqual(self.merge(homes, self.feed, *reversed(rows(1, 2000, 3000)), now=at(3)), (homes, []))
        keyed = lambda n, key, rent: record(self.feed, None, at=at(n), key=key, rent__gross=rent)
        reads, homes = [keyed(0, None, 3000), keyed(1, None, 3000), keyed(2, "k1", 3000), keyed(3, "k1", 3200)], []
        for r in reads:
            homes, _ = self.merge(homes, self.feed, r, now=at(3))
        self.assertEqual((len(homes), self.merge(homes, self.feed, reads[1], now=at(3))), (1, (homes, [])))

    def test_an_old_file_read_late_is_not_news(self):
        at = lambda n: NOW + n * 24 * HOUR
        out, _ = self.merge([], self.site, record(self.site, at=at(1), rent__gross=None, rent__net_effective=2750), now=at(1))
        out, _ = self.merge(out, self.site, record(self.site, at=at(2)), now=at(2))
        out, _ = self.merge(out, self.feed, record(self.feed, at=at(3), rent__net_effective=2600), now=at(3))
        _, changes = self.merge(out, self.site, record(self.site, at=at(0), rent__gross=3300), now=at(3))
        self.assertEqual(changes, [])

    def test_one_moment_written_in_two_time_zones(self):
        out, _ = self.merge([], self.site, record(self.site))
        again = record(self.site, at=NOW.astimezone(timezone.utc))
        self.assertEqual(self.merge(out, self.site, again), (out, []))

    def test_available_now_is_judged_by_the_citys_own_day(self):
        late = NOW.replace(hour=23)
        for at in (late, late.astimezone(timezone.utc)):        # one moment, but already tomorrow in UTC
            out, _ = self.merge([], self.site, record(self.site, at=late, available_from="now"), now=late)
            out, _ = self.merge(out, self.feed, record(self.feed, at=at, available_from="2030-01-11"), now=late)
            self.assertEqual([c["field"] for c in out[0]["conflicts"]], ["available_from"])

    def test_homes_sharing_a_link_do_not_swap(self):
        def rows(at, *rents):
            out = [record(self.feed, None, at=at, url="https://a.example.com/x", rent__gross=r) for r in rents]
            for r, rent in zip(out, rents):
                r["observation"]["id"] += f"-{rent}"
            return out
        out, _ = self.merge([], self.feed, *rows(NOW, 2000, 3000))
        for rents in ((3000, 2000), (3100, 2000)):
            out, changes = self.merge(out, self.feed, *rows(NOW + HOUR, *rents), now=NOW + HOUR)
        self.assertEqual([l["rent"]["gross"] for l in out], [2000, 3100])
        self.assertEqual([c["text"].split(" dropped")[0].split(" rose ")[-1] for c in changes], ["from $3,000 to $3,100."])

    def test_the_official_source_wins_and_the_other_claim_is_kept(self):
        out, _ = self.merge([], self.site, record(self.site, rent__gross=3000))
        out, changes = self.merge(out, self.feed, record(self.feed, at=NOW + HOUR, rent__gross=2700), now=NOW + HOUR)
        l = out[0]
        self.assertEqual(l["rent"]["gross"], 3000)
        self.assertEqual([c["field"] for c in l["conflicts"]], ["rent.gross"])
        self.assertEqual(len(l["observations"]), 2)
        self.assertEqual(changes, [])

    def test_rent_quoted_with_and_without_fees_is_one_rent(self):
        out, _ = self.merge([], self.site, record(self.site, rent__gross=3000, rent__required_fees=60))
        out, _ = self.merge(out, self.feed, record(self.feed, at=NOW + HOUR, rent__gross=3060), now=NOW + HOUR)
        self.assertEqual(out[0]["conflicts"], [])

    def test_a_net_rent_does_not_outlive_its_listed_rent(self):
        out, _ = self.merge([], self.feed, record(self.feed, rent__gross=3000, rent__net_effective=2750, rent__concession="One month free"))
        out, _ = self.merge(out, self.site, record(self.site, at=NOW + HOUR, rent__gross=2900), now=NOW + HOUR)
        self.assertEqual((out[0]["rent"]["gross"], out[0]["rent"]["net_effective"], out[0]["rent"]["concession"]), (2900, None, None))
        self.assertTrue(any("no longer applies" in f["text"] for f in out[0]["flags"]))

    def test_price_changes_are_recorded_once(self):
        out, _ = self.merge([], self.site, record(self.site))
        later = NOW + timedelta(days=1)
        out, changes = self.merge(out, self.site, record(self.site, at=later, rent__gross=2800), now=later)
        self.assertEqual([c["type"] for c in changes], ["price"])
        self.assertIn("dropped from $3,000 to $2,800", changes[0]["text"])
        self.assertEqual([p["gross"] for p in out[0]["price_history"]], [3000, 2800])

    def test_an_older_export_adds_history_but_not_news(self):
        out, _ = self.merge([], self.site, record(self.site))
        old = NOW - timedelta(days=5)
        out, changes = self.merge(out, self.feed, record(self.feed, at=old, hint="rented", rent__gross=2500, features__pets="allowed"))
        l = out[0]
        self.assertEqual((l["status"], l["rent"]["gross"], l["features"]["pets"]), ("active", 3000, "allowed"))
        self.assertEqual(l["first_seen_at"], old.isoformat())
        self.assertEqual([c["type"] for c in changes], [])

    def test_hearing_the_same_again_only_moves_the_date(self):
        out, _ = self.merge([], self.site, record(self.site))
        id_, later = out[0]["observations"][0]["id"], NOW + timedelta(days=3)
        out, _ = self.merge(out, self.site, record(self.site, at=later), now=later)
        self.assertEqual([o["id"] for o in out[0]["observations"]], [id_])
        self.assertEqual(freshness(out[0], later)["days"], 0)

    def test_a_corrected_row_with_the_same_date_wins(self):
        out, _ = self.merge([], self.feed, record(self.feed, rent__gross=3000))
        fixed = record(self.feed, rent__gross=3100)
        fixed["observation"]["id"] = "feed-corrected"
        out, _ = self.merge(out, self.feed, fixed)
        self.assertEqual(out[0]["rent"]["gross"], 3100)

    def test_nothing_said_stays_null(self):
        l = one()
        self.assertTrue(all(v is None for v in l["features"].values()))
        self.assertIsNone(l["rent"]["required_fees"])
        self.assertNotIn("features.pets", l["field_sources"])

    def test_same_street_in_two_towns(self):
        out, _ = self.merge([], self.feed, record(self.feed, building=None, building__address="1 Pier St, Eastport"),
                            record(self.feed, building=None, building__address="1 Pier St, Westport", key="w"))
        self.assertEqual(len({l["building"]["id"] for l in out}), 2)
        _, changes = self.merge(out, self.feed, record(self.feed, "9", building=None, building__address="1 Pier St"))
        self.assertIn("more than one building", changes[0]["text"])

    def test_provenance_names_the_source(self):
        fact = field_provenance(one(self.site), [self.site])["rent.gross"]
        self.assertEqual((fact["value"], fact["source"], fact["method"]), (3000, "Tower Site", "documented_api"))

    def test_a_manual_note_from_the_phone(self):
        out, _ = self.merge([], self.site, record(self.site))
        said = manual_entry({"address": "1 Pier Street", "unit": "12C", "status": "rented"}, self.typed, CITY, NOW + HOUR)
        out, _ = self.pipe.merge(out, said, self.typed, NOW + HOUR)
        self.assertEqual(out[0]["status"], "unconfirmed")

    def test_a_home_known_only_from_saved_files_is_provisional(self):
        mine = export()
        file = lambda at: read(mine, record(mine, at=at), complete=False)
        out, _ = self.pipe.merge([], file(NOW), mine, NOW)
        self.assertIn("in a file you saved, 3 days old", provisional(out[0], NOW + timedelta(days=3))["text"])
        out, _ = self.pipe.merge(out, file(NOW + HOUR), mine, NOW + HOUR)        # a second file is still only a file
        self.assertEqual(provisional(out[0], NOW + HOUR)["days"], 0)
        looked, _ = self.pipe.merge(out, manual_entry({"address": "1 Pier Street", "unit": "12C", "status": "active"}, self.typed, CITY, NOW + HOUR), self.typed, NOW + HOUR)
        listed, _ = self.merge(out, self.site, record(self.site, at=NOW + HOUR), now=NOW + HOUR)
        self.assertEqual([provisional(x[0], NOW + HOUR) for x in (looked, listed)], [None, None])
        same = manual_entry({"address": "1 Pier Street", "unit": "12C", "rent": 3000}, mine, CITY, NOW)       # typed under the file's own source name
        rows = ExportFile(mine, NOW.isoformat())
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.csv"
            path.write_text("address,unit,rent\n1 Pier Street,12C,3000\n")
            out, _ = self.pipe.merge([], rows.fetch(context(files=[path])), mine, NOW)
        self.assertTrue(provisional(out[0], NOW))
        out, _ = self.pipe.merge(out, same, mine, NOW)
        self.assertIsNone(provisional(out[0], NOW))

    def test_an_export_alone_does_not_confirm(self):
        out, _ = self.pipe.merge([], ExportFile(export()).fetch(context(files=[SAMPLE / "saved-homes.csv"])), export(), NOW)
        self.assertEqual({l["id"]: l["status"] for l in out}, {"1-pier-st-12c": "active", "40-ropewalk-5": "unconfirmed", "9-kiln-lane-2": "active", "3-tide-row-b": "rented"})

    def test_both_example_cities_merge(self):
        for name in ("harbor-city", "lindenstadt"):
            city, sources, records = (example(name, n) for n in ("city", "sources", "source-records"))
            pipe, out = Listings(city, sources), []
            now = max(contracts.moment(r["observation"]["observed_at"]) for r in records)
            for s in sources:
                mine = [r for r in records if r["observation"]["source_id"] == s["id"]]
                out, _ = pipe.merge(out, read(s, *mine), s, now)
            self.assertEqual(len(out), len(records))


class OldTerms(unittest.TestCase):
    """A concession, a net rent and fees belong to the rent they were quoted with."""
    OFFER = {"rent__concession": "One month free", "rent__required_fees": 50, "rent__fees_note": "Amenity fee, $50"}

    def setUp(self):
        self.site, self.feed, self.typed = source(), source("feed", "aggregator", complete=False), user_source("typed", "Added by hand", CITY, "manual_entry")
        self.pipe = Listings(CITY, [self.site, self.feed, self.typed])

    def run_reads(self, *reads):
        """reads: (source, claims), a day apart."""
        homes = []
        for n, (src, claims) in enumerate(reads):
            at = NOW + n * 24 * HOUR
            homes, _ = self.pipe.merge(homes, read(src, record(src, at=at, **claims)), src, at)
        return homes[0]

    def terms(self, l):
        return tuple(l["rent"][k] for k in ("gross", "net_effective", "concession", "required_fees"))

    def test_a_new_rent_ends_the_old_offer(self):
        for net in ({}, {"rent__net_effective": 2750}):
            l = self.run_reads((self.site, {**self.OFFER, **net}), (self.site, {"rent__gross": 3200}))
            self.assertEqual(self.terms(l), (3200, None, None, None), net)
            self.assertNotIn("rent.concession", l["field_sources"])
            self.assertIsNone(l["rent"].get("fees_note"))
            words = " ".join(f["text"] for f in l["flags"])
            for said in ("One month free", "$50", "no longer applies" if net else "Ask"):
                self.assertIn(said, words)
            self.assertEqual(lapsed_terms(l)["rent.required_fees"], 50)

    def test_a_drop_ends_it_too(self):
        self.assertEqual(self.terms(self.run_reads((self.site, self.OFFER), (self.site, {"rent__gross": 2900}))), (2900, None, None, None))

    def test_a_rise_by_exactly_the_fee_is_still_a_new_rent(self):
        self.assertEqual(self.terms(self.run_reads((self.site, self.OFFER), (self.site, {"rent__gross": 3050}))), (3050, None, None, None))

    def test_silence_at_the_same_rent_changes_nothing(self):
        l = self.run_reads((self.site, self.OFFER), (self.site, {"size__area": 700}))
        self.assertEqual((self.terms(l), l["flags"], lapsed_terms(l)), ((3000, None, "One month free", 50), [], {}))

    def test_terms_said_again_with_the_new_rent_count(self):
        l = self.run_reads((self.site, self.OFFER), (self.site, {"rent__gross": 3200, "rent__concession": "Two weeks free", "rent__required_fees": 60}))
        self.assertEqual((self.terms(l), l["flags"]), ((3200, None, "Two weeks free", 60), []))

    def test_going_back_to_the_old_rent_does_not_revive_the_offer(self):
        l = self.run_reads((self.site, self.OFFER), (self.site, {"rent__gross": 3200}), (self.site, {}))
        self.assertEqual(self.terms(l), (3000, None, None, None))

    def test_the_building_changing_its_rent_ends_what_others_said(self):
        for teller in (self.feed, self.typed):
            l = self.run_reads((self.site, {}), (teller, self.OFFER), (self.site, {"rent__gross": 3200}))
            self.assertEqual(self.terms(l), (3200, None, None, None), teller["id"])

    def test_terms_from_a_call_need_no_rent_of_their_own(self):
        call = {**self.OFFER, "rent__gross": None}
        self.assertEqual(self.terms(self.run_reads((self.site, {}), (self.typed, call))), (3000, None, "One month free", 50))
        self.assertEqual(self.terms(self.run_reads((self.site, {}), (self.typed, call), (self.site, {"rent__gross": 3200}))), (3200, None, None, None))

    def test_a_standing_disagreement_keeps_the_fee_but_not_the_other_offer(self):
        l = self.run_reads((self.site, {"rent__gross": 3200}), (self.feed, self.OFFER))
        self.assertEqual(self.terms(l), (3200, None, None, 50))
        self.assertTrue(l["conflicts"])

    def test_only_net_rents_are_compared_with_each_other(self):
        net = lambda n, **more: {"rent__gross": None, "rent__net_effective": n, **more}
        l = self.run_reads((self.site, net(2750, **self.OFFER)), (self.site, net(2600)))
        self.assertEqual(self.terms(l), (None, 2600, None, None))

    def test_an_old_export_read_late_brings_nothing_back(self):
        out, _ = self.pipe.merge([], read(self.site, record(self.site, at=NOW + 48 * HOUR, rent__gross=3200)), self.site, NOW + 48 * HOUR)
        out, _ = self.pipe.merge(out, read(self.site, record(self.site, **self.OFFER)), self.site, NOW + 48 * HOUR)
        self.assertEqual(self.terms(out[0]), (3200, None, None, None))

    def test_a_rent_repeated_before_it_changed_still_ends_the_fee(self):
        """Repeating a rent moves its date past the day the fee was quoted; the change after it must still count."""
        fee = {"rent__gross": None, "rent__required_fees": 50}
        l = self.run_reads((self.feed, {}), (self.typed, fee), (self.feed, {}), (self.feed, {"rent__gross": 3200}))
        self.assertEqual(self.terms(l), (3200, None, None, None))

    def test_hearing_the_new_rent_again_does_not_end_terms_quoted_with_it(self):
        call = {**self.OFFER, "rent__gross": None}
        for teller, said in ((self.typed, call), (self.feed, self.OFFER)):
            l = self.run_reads((self.site, {"rent__gross": 2900}), (self.site, {}), (teller, said), (self.site, {}), (self.site, {}))
            self.assertEqual(self.terms(l), (3000, None, "One month free", 50), teller["id"])
            self.assertEqual(len(l["observations"]), 3)

    def test_a_standing_disagreement_keeps_the_fee_in_any_order(self):
        site = (self.site, {"rent__gross": 3200})
        for reads in ([site, (self.feed, self.OFFER), site], [(self.feed, self.OFFER), site], [(self.feed, self.OFFER), site, (self.feed, self.OFFER), site]):
            self.assertEqual(self.terms(self.run_reads(*reads)), (3200, None, None, 50))

    def test_a_current_answer_shows_even_when_the_building_said_something_older(self):
        l = self.run_reads((self.site, self.OFFER), (self.site, {"rent__gross": 3200}), (self.typed, {"rent__gross": None, "rent__required_fees": 75}))
        self.assertEqual((l["rent"]["required_fees"], l["conflicts"], lapsed_terms(l).get("rent.required_fees")), (75, [], None))

    def test_a_fee_that_ended_does_not_vouch_for_another_offer(self):
        """Rents that differ by a fee are one rent, but only while that fee applies."""
        now, theirs = (self.site, {"rent__gross": 3100}), {"rent__gross": 3000, "rent__concession": "One month free"}
        l = self.run_reads((self.site, {"rent__gross": 2900, "rent__required_fees": 100}), now, (self.feed, theirs))
        self.assertEqual((l["rent"]["concession"], [c["field"] for c in l["conflicts"]]), (None, ["rent.gross"]))
        l = self.run_reads((self.site, {"rent__gross": 2900, "rent__required_fees": 200}), now, (self.feed, {**theirs, "rent__required_fees": 100}))
        self.assertEqual((l["rent"]["concession"], l["rent"]["required_fees"], l["conflicts"]), ("One month free", 100, []))

    def test_a_fee_that_ended_does_not_hide_a_disagreement(self):
        l = self.run_reads((self.site, {"rent__required_fees": 100}), (self.site, {"rent__gross": 3100}), (self.feed, {"rent__gross": 3200}))
        self.assertEqual([c["field"] for c in l["conflicts"]], ["rent.gross"])

    def test_the_highest_earlier_fee_is_the_one_to_ask_about(self):
        l = self.run_reads((self.site, {"rent__required_fees": 150}), (self.feed, {"rent__required_fees": 20}), (self.site, {"rent__gross": 3250}))
        self.assertEqual((l["rent"]["required_fees"], lapsed_terms(l)["rent.required_fees"]), (None, 150))
        l = self.run_reads((self.site, {"rent__required_fees": 150}), (self.site, {"rent__required_fees": 20}), (self.site, {"rent__gross": 3250}))
        self.assertEqual(lapsed_terms(l)["rent.required_fees"], 20)

    def in_every_order(self, *reads):
        """The shown terms for each order the same dated reads could be imported in, in date order first."""
        dated = [(src, record(src, at=NOW + n * 24 * HOUR, **claims)) for n, (src, claims) in enumerate(reads)]
        found = []
        for order in itertools.permutations(dated):
            homes = []
            for src, r in order:
                homes, _ = self.pipe.merge(homes, read(src, r), src, NOW + 30 * 24 * HOUR)
            self.assertEqual(len(homes), 1)
            contracts.require("listing", homes[0])
            again = homes
            for src, r in dated:
                again, _ = self.pipe.merge(again, read(src, r), src, NOW + 30 * 24 * HOUR)
            self.assertEqual(again, homes)
            found.append(self.terms(homes[0]))
        return found

    def test_the_order_files_are_imported_in_does_not_matter(self):
        rent, offer, call = lambda n: {"rent__gross": n}, self.OFFER, {**self.OFFER, "rent__gross": None}
        for name, want, *reads in (
                ("an old offer shown", (3000, None, None, 50), (self.site, rent(3000)), (self.feed, rent(3200)), (self.feed, call), (self.feed, rent(3200))),
                ("a current offer hidden", (3200, None, "One month free", 50), (self.site, rent(3200)), (self.typed, rent(3000)), (self.typed, rent(3200)), (self.typed, call), (self.typed, rent(3200))),
                ("a read in the middle of a long run", (3000, None, "One month free", 50), (self.site, rent(3000)), (self.site, rent(3200)), (self.site, rent(3000)), (self.typed, call), (self.site, rent(3000))),
                ("a run on both sides", (3000, None, None, None), (self.site, offer), (self.site, offer), (self.site, rent(3200)), (self.site, rent(3000)), (self.site, rent(3000)))):
            self.assertEqual(set(self.in_every_order(*reads)), {want}, name)

    def test_a_very_long_run_stays_small_and_never_revives_an_offer(self):
        """Stays collapsed to one observation per run while retaining every read timestamp."""
        homes, _ = self.pipe.merge([], read(self.site, record(self.site, at=NOW - HOUR, **self.OFFER)), self.site, NOW + 900 * HOUR)
        for n in range(130):
            homes, _ = self.pipe.merge(homes, read(self.site, record(self.site, at=NOW + n * HOUR, rent__gross=3200)), self.site, NOW + 900 * HOUR)
        run = max(homes[0]["observations"], key=lambda o: o["observed_at"])
        self.assertEqual((len(homes[0]["observations"]), run["earlier_reads"][0]), (2, NOW.isoformat()))
        self.assertEqual(len(run["earlier_reads"]), 129)
        self.assertEqual(self.terms(homes[0]), (3200, None, None, None))

    def test_replaying_a_repeated_read_adds_no_history(self):
        reads = [record(self.site, at=NOW + n * 24 * HOUR, **c) for n, c in enumerate(({}, {}, {"rent__gross": 3200}))]
        once = []
        for r in reads:
            once, _ = self.pipe.merge(once, read(self.site, r), self.site, NOW + 96 * HOUR)
        self.assertEqual(len(once[0]["observations"]), 2)
        twice, changes = once, []
        for r in reads:
            twice, more = self.pipe.merge(twice, read(self.site, r), self.site, NOW + 96 * HOUR)
            changes += more
        self.assertEqual((twice, changes), (once, []))

    def test_the_same_reads_twice_change_nothing(self):
        reads = [(self.site, record(self.site, at=NOW + n * 24 * HOUR, **c)) for n, c in enumerate((self.OFFER, {"rent__gross": 3200}))]
        once = []
        for src, r in reads:
            once, _ = self.pipe.merge(once, read(src, r), src, NOW + 48 * HOUR)
        twice = once
        for src, r in reads:
            twice, _ = self.pipe.merge(twice, read(src, r), src, NOW + 48 * HOUR)
        self.assertEqual(once, twice)


class GoneOrFailed(unittest.TestCase):
    """The distinction the whole design rests on."""

    def setUp(self):
        self.site = source()
        self.pipe = Listings(CITY, [self.site])
        self.both = [record(self.site, "1A"), record(self.site, "2B")]
        self.homes, _ = self.pipe.merge([], read(self.site, *self.both), self.site, NOW)

    def check(self, answer, now, homes=None, health=None):
        return check_source(self.pipe, homes or self.homes, Adapter(self.site, answer), context(now), health)

    def later(self, n, *units, **kw):
        at = NOW + n * HOUR
        return read(self.site, *(record(self.site, u, at) for u in units), **kw)

    def test_failures_change_no_listing(self):
        health = None
        for n, (error, status) in enumerate(((SourceError("Timed out."), "error"), (Blocked("HTTP 403."), "blocked"), (NeedsSetup("No key."), "needs_setup"), (KeyError("units"), "error"),
                                             (None, "error")), 1):
            homes, changes, health = self.check(error, NOW + n * HOUR, health=health)
            self.assertEqual((homes, changes), (self.homes, []))
            self.assertEqual((health["status"], health["failures"]), (status, n))
        homes, _, health = self.check(self.later(9, "1A", "2B"), NOW + 9 * HOUR, health=health)
        self.assertEqual((health["status"], health["failures"], health["last_ok_at"]), ("ok", 0, "2030-01-10T18:00:00-02:00"))

    def test_a_broken_record_is_a_failed_check(self):
        bad = record(self.site, "1A", NOW + HOUR)
        bad["observation"]["claims"]["rent.gross"] = "lots"
        homes, _, health = self.check(read(self.site, bad), NOW + HOUR)
        self.assertEqual((homes, health["status"]), (self.homes, "error"))

    def test_one_miss_is_a_question_and_two_are_an_answer(self):
        homes, changes, _ = self.check(self.later(1, "1A"), NOW + HOUR)
        self.assertEqual((homes[1]["status"], homes[1]["missed_checks"], changes), ("unconfirmed", 1, []))
        homes, changes, _ = self.check(self.later(2, "1A"), NOW + 2 * HOUR, homes)
        self.assertEqual((homes[1]["status"], homes[1]["missed_checks"]), ("gone", 2))
        self.assertEqual([c["type"] for c in changes], ["gone"])
        homes, changes, _ = self.check(self.later(3, "1A", "2B"), NOW + 3 * HOUR, homes)
        self.assertEqual((homes[1]["status"], homes[1]["missed_checks"], homes[1]["flags"]), ("active", 0, []))
        self.assertEqual([c["type"] for c in changes], ["back"])

    def test_a_failure_between_two_misses_does_not_count(self):
        homes, _, _ = self.check(self.later(1, "1A"), NOW + HOUR)
        homes, _, _ = self.check(SourceError("Down."), NOW + 2 * HOUR, homes)
        self.assertEqual((homes[1]["status"], homes[1]["missed_checks"]), ("unconfirmed", 1))

    def test_reads_that_prove_nothing(self):
        partial = source(complete=False)
        for name, src, answer in (("empty", self.site, self.later(1)), ("not complete", self.site, self.later(1, "1A", complete=False)),
                                  ("a row unread", self.site, self.later(1, "1A", skipped=["row 2"])), ("partial source", partial, self.later(1, "1A"))):
            homes, _ = self.pipe.merge(self.homes, answer, src, NOW + HOUR)
            self.assertEqual((homes[1]["status"], homes[1]["missed_checks"]), ("active", 0), name)

    def test_a_replayed_read_is_not_a_second_look(self):
        answer = self.later(1, "1A")
        homes, _ = self.pipe.merge(self.homes, answer, self.site, NOW + HOUR)
        homes, _ = self.pipe.merge(homes, answer, self.site, NOW + 48 * HOUR)
        self.assertEqual((homes[1]["status"], homes[1]["missed_checks"]), ("unconfirmed", 1))

    def test_a_read_with_a_home_left_out_is_partial(self):
        homes = self.homes
        for n in (1, 2):
            late = record(self.site, "2B", NOW + (n + 1) * HOUR)
            homes, changes = self.pipe.merge(homes, read(self.site, record(self.site, "1A", NOW + n * HOUR), late), self.site, NOW + n * HOUR)
            self.assertIn("left out", changes[0]["text"])
        self.assertEqual((homes[1]["status"], homes[1]["missed_checks"]), ("active", 0))

    def test_being_listed_with_an_old_date_breaks_the_run(self):
        homes, _ = self.pipe.merge(self.homes, self.later(1, "1A"), self.site, NOW + HOUR)
        homes, _ = self.pipe.merge(homes, read(self.site, record(self.site, "1A", NOW + 2 * HOUR), self.both[1]), self.site, NOW + 2 * HOUR)
        self.assertEqual((homes[1]["status"], homes[1]["missed_checks"]), ("unconfirmed", 0))
        homes, _ = self.pipe.merge(homes, self.later(3, "1A"), self.site, NOW + 3 * HOUR)
        self.assertEqual((homes[1]["status"], homes[1]["missed_checks"]), ("unconfirmed", 1))

    def test_an_old_full_read_does_not_bring_a_gone_home_back(self):
        homes = self.homes
        for n in (1, 2):
            homes, _ = self.pipe.merge(homes, self.later(n, "1A"), self.site, NOW + n * HOUR)
        homes, changes = self.pipe.merge(homes, self.later(-24, "1A", "2B"), self.site, NOW + 3 * HOUR)
        self.assertEqual((homes[1]["status"], homes[1]["missed_checks"], changes), ("gone", 2, []))
        self.assertTrue(any("No longer on" in f["text"] for f in homes[1]["flags"]))

    def test_two_looks_in_a_row_are_one_look(self):
        homes, _ = self.pipe.merge(self.homes, self.later(1, "1A"), self.site, NOW + HOUR)
        for minutes in (0, 5):
            homes, _ = self.pipe.merge(homes, self.later(1, "1A"), self.site, NOW + HOUR + timedelta(minutes=minutes))
        self.assertEqual(homes[1]["missed_checks"], 1)

    def test_a_home_the_source_never_listed_cannot_leave_it(self):
        feed = source("feed", "aggregator", complete=False, method="public_feed")
        homes, _ = self.pipe.merge(self.homes, read(feed, record(feed, "9Z")), feed, NOW)
        for n in (1, 2, 3):
            homes, _ = self.pipe.merge(homes, self.later(n, "1A", "2B"), self.site, NOW + n * HOUR)
        self.assertEqual((homes[2]["status"], homes[2]["missed_checks"]), ("unconfirmed", 0))

    def test_replaying_a_feed_cannot_clear_a_later_building_warning(self):
        feed = source("feed", "aggregator", complete=False, method="public_feed")
        original = read(feed, record(feed, "9Z"))
        homes, _ = self.pipe.merge(self.homes, original, feed, NOW)
        self.assertEqual(homes[2]["status"], "active")
        warned, _ = self.pipe.merge(homes, self.later(1, "1A", "2B"), self.site, NOW + HOUR)
        self.assertEqual((warned[2]["status"], warned[2]["missed_checks"]), ("unconfirmed", 0))

        replayed, changes = self.pipe.merge(warned, original, feed, NOW + 2 * HOUR)
        self.assertEqual(replayed[2]["status"], "unconfirmed")
        self.assertEqual((replayed, changes), (warned, []))
        fresh = read(feed, record(feed, "9Z", NOW + 3 * HOUR))
        updated, _ = self.pipe.merge(replayed, fresh, feed, NOW + 3 * HOUR)
        self.assertEqual(updated[2]["status"], "active")

    def test_a_feed_cannot_bring_back_what_the_building_took_down(self):
        homes = self.homes
        for n in (1, 2):
            homes, _ = self.pipe.merge(homes, self.later(n, "1A"), self.site, NOW + n * HOUR)
        feed = source("feed", "aggregator", complete=False, method="public_feed")
        homes, _ = self.pipe.merge(homes, read(feed, record(feed, "2B", NOW + 3 * HOUR)), feed, NOW + 3 * HOUR)
        self.assertEqual(homes[1]["status"], "gone")

    def test_a_building_known_by_another_id_is_still_covered(self):
        feed = source("feed", "aggregator", complete=False, method="public_feed")
        homes, _ = self.pipe.merge([], read(feed, record(feed, "1A", building=None)), feed, NOW)
        homes, _ = self.pipe.merge(homes, read(self.site, *self.both), self.site, NOW)
        self.assertEqual({l["building"]["id"] for l in homes}, {"1-pier-street"})
        homes, _ = self.pipe.merge(homes, self.later(1, "1A"), self.site, NOW + HOUR)
        self.assertEqual(next(l for l in homes if l["unit"] == "2B")["missed_checks"], 1)

    def test_a_source_that_is_not_cleared_is_never_read(self):
        class Tripwire(Adapter):
            def fetch(self, context):
                raise AssertionError("read anyway")
        shut = source()
        shut["access"].update(permission="unclear", automated=False)
        _, _, health = check_source(self.pipe, self.homes, Tripwire(shut, None), context())
        self.assertIn("not cleared", health["message"])
        needs = {**source(), "requires_env": ["TOWER_KEY"]}
        _, _, health = check_source(self.pipe, self.homes, Tripwire(needs, None), context())
        self.assertEqual(health["status"], "needs_setup")


class ReplayIntegrity(unittest.TestCase):
    """Long-run chronological equivalence, replay idempotence, identity safety, and legacy bounds."""
    URL = "https://a.example.com/building"

    def setUp(self):
        self.site = source("tower-site", "official_building", complete=True, method="documented_api")
        self.feed = source("feed", "aggregator", complete=False, method="public_feed")
        self.typed = user_source("typed", "Added by hand", CITY, "manual_entry")
        self.pipe = Listings(CITY, [self.site, self.feed, self.typed])

    @staticmethod
    def at(k):
        return NOW + timedelta(minutes=int(k * 60))

    @staticmethod
    def terms(l):
        return tuple(l["rent"][k] for k in ("gross", "net_effective", "concession", "required_fees"))

    def pair(self, src, k, c1, c2, url=URL):
        r1 = record(src, None, at=self.at(k), url=url, **c1)
        r2 = record(src, None, at=self.at(k), url=url, **c2)
        r1["observation"]["id"] += "-0"
        r2["observation"]["id"] += "-1"
        return r1, r2

    @staticmethod
    def truncate_legacy(homes, keep=100):
        """Simulates a listing persisted by legacy KEEP_READS=100 truncation."""
        out = copy.deepcopy(homes)
        for l in out:
            for o in l["observations"]:
                earlier = o.get("earlier_reads", [])
                if len(earlier) > keep:
                    o["earlier_reads"] = [earlier[0], *earlier[1 - keep:]]
        return out

    def test_boundary_read_counts_retain_all_timestamps(self):
        for n in (99, 100, 101, 102, 130):
            with self.subTest(n=n):
                homes = []
                times = [self.at(i) for i in range(n)]
                for t in times:
                    homes, _ = self.pipe.merge(homes, read(self.site, record(self.site, at=t, rent__gross=3000)), self.site, self.at(n + 5))
                self.assertEqual(len(homes[0]["observations"]), 1)
                self.assertEqual(_reads(homes[0]["observations"][0]), times)

    def test_late_split_and_same_time_correction_preserve_terms_costs_verdict_and_drafts(self):
        offer = {
            "rent__gross": None, "rent__net_effective": 2750, "rent__concession": "One month free",
            "rent__required_fees": 50, "rent__fees_note": "Amenity fee $50", "rent__lease_months": 12,
        }
        p = prefs(
            budget__hard_max=3040, budget__include_required_fees=True, budget__over_limit="rule_out",
            lease_months__min=12, lease_months__max=None, lease_months__strength="must",
            contact__drafts_enabled=True,
        )
        p.update(destinations=[], move_in={"earliest": None, "latest": None}, bedrooms={"min": 0, "max": None}, wants=[])
        contracts.require("preferences", p)

        for n in (99, 100, 101, 102, 130):
            for split_at, tag in ((0.5, "between"), (0, "same-time-start")):
                with self.subTest(n=n, split=tag):
                    now_eval = self.at(n)
                    reads = [(self.site, record(self.site, at=self.at(i), rent__gross=3000)) for i in range(n)]
                    spike = record(self.site, at=self.at(split_at), rent__gross=3200)
                    spike["observation"]["id"] += "-corr"
                    offer_rec = (self.typed, record(self.typed, at=self.at(1.5), **offer))

                    chrono_seq = [reads[0], (self.site, spike), reads[1], offer_rec, *reads[2:]]
                    late_seq = [*reads, offer_rec, (self.site, spike)]
                    hc, hl = [], []
                    for src, rec in chrono_seq:
                        hc, _ = self.pipe.merge(hc, read(src, rec, complete=False), src, now_eval)
                    for src, rec in late_seq:
                        hl, _ = self.pipe.merge(hl, read(src, rec, complete=False), src, now_eval)

                    self.assertEqual(self.terms(hl[0]), (3000, 2750, "One month free", 50))
                    self.assertEqual(self.terms(hl[0]), self.terms(hc[0]))
                    self.assertEqual(hl[0]["rent"].get("fees_note"), "Amenity fee $50")
                    self.assertEqual(lapsed_terms(hl[0]), {})
                    self.assertIsNone(stated(hl[0], "rent.lease_months", now_eval)["problem"])

                    sc = Shortlist(sources=[self.site, self.feed, self.typed]).shortlist(CITY, p, hc, [], {}, now_eval)["entries"][0]
                    sl = Shortlist(sources=[self.site, self.feed, self.typed]).shortlist(CITY, p, hl, [], {}, now_eval)["entries"][0]
                    self.assertEqual((sl["verdict"], sl["monthly_cost"], sl["score"]), ("fit", 2800, sc["score"]))
                    self.assertEqual(Drafts(CITY).write("inquiry", p, hl[0], now_eval)["asks"], Drafts(CITY).write("inquiry", p, hc[0], now_eval)["asks"])

    def test_late_split_preserves_fees_conflicts_and_user_resolution(self):
        for n in (101, 102, 130):
            with self.subTest(n=n):
                now_eval = self.at(n)
                reads = [(self.site, record(self.site, at=self.at(i), rent__gross=3000)) for i in range(n)]
                fee_rec = (self.typed, record(self.typed, at=self.at(1.5), rent__gross=None, rent__required_fees=50))
                feed_rec = (self.feed, record(self.feed, at=self.at(n - 1), rent__gross=3050, rent__concession="Half month free", rent__lease_months=12))
                spike = (self.site, record(self.site, at=self.at(0.5), rent__gross=3200))

                hl = []
                for src, rec in [*reads, fee_rec, feed_rec, spike]:
                    hl, _ = self.pipe.merge(hl, read(src, rec, complete=False), src, now_eval)
                h_feed, _ = self.pipe.merge([], read(self.feed, feed_rec[1], complete=False), self.feed, now_eval)
                res = settle(h_feed[0], "rent.lease_months", 12, "asked", now_eval.date().isoformat(), CITY, now_eval)
                ans = answers(hl[0], [res], CITY, now_eval)["rent.lease_months"]

                self.assertEqual(self.terms(hl[0]), (3000, None, "Half month free", 50))
                self.assertEqual(hl[0]["conflicts"], [])
                self.assertEqual((ans["active"], ans["reason"]), (True, None))

    def test_post_split_replay_is_idempotent_and_never_revives_stale_offer(self):
        for n in (101, 102, 130):
            with self.subTest(n=n):
                now_eval = self.at(n)
                reads = [(self.site, record(self.site, at=self.at(i), rent__gross=3000)) for i in range(n)]
                corr_t1 = record(self.site, at=self.at(1), rent__gross=3200)
                corr_t1["observation"]["id"] += "-corr"
                stale_offer = (self.typed, record(self.typed, at=self.at(1.5), rent__gross=None, rent__concession="Stale 3200 offer", rent__required_fees=75))

                hl = []
                for src, rec in [*reads, stale_offer, (self.site, corr_t1)]:
                    hl, _ = self.pipe.merge(hl, read(src, rec, complete=False), src, now_eval)
                self.assertEqual(self.terms(hl[0]), (3000, None, None, None))
                after, ch = self.pipe.merge(hl, read(self.site, reads[1][1], complete=False), self.site, now_eval)
                self.assertEqual((after, ch), (hl, []))
                self.assertEqual(self.terms(after[0]), (3000, None, None, None))

                # Unsplit control (1F) and splits at t_0.5 / t_1.5 (1E)
                for split_at in (None, 0.5, 1.5):
                    h = []
                    seq = [*reads] if split_at is None else [*reads, (self.site, record(self.site, at=self.at(split_at), rent__gross=3200))]
                    for src, rec in seq:
                        h, _ = self.pipe.merge(h, read(src, rec, complete=False), src, now_eval)
                    again, more = self.pipe.merge(h, read(self.site, reads[1][1], complete=False), self.site, now_eval)
                    self.assertEqual((again, more), (h, []), split_at)

    def test_nameless_shared_url_replays_avoid_contamination_verdict_flip_and_phantoms(self):
        p = prefs(budget__comfort_max=1900, budget__hard_max=2040, budget__include_required_fees=True, budget__over_limit="rule_out")
        p.update(destinations=[], move_in={"earliest": None, "latest": None}, bedrooms={"min": 0, "max": None},
                 wants=[{"feature": "pets", "accept": ["allowed"], "strength": "must"}])
        contracts.require("preferences", p)

        for n in (101, 102, 130):
            with self.subTest(n=n):
                now_eval = self.at(n + 5)
                # 2A / 2B: reversed batch replay, same-order control, and single-row replay preserving H1 offer/fees/verdict
                homes = []
                r1_init, r2_init = self.pair(
                    self.feed, -1,
                    {"rent__gross": 2000, "rent__net_effective": 1833, "rent__concession": "One month free", "rent__required_fees": 50, "hint": "active"},
                    {"rent__gross": 3000, "features__pets": "not_allowed", "hint": "active"},
                )
                homes, _ = self.pipe.merge(homes, read(self.feed, r1_init, r2_init, complete=False), self.feed, now_eval)
                batches = [self.pair(self.feed, i, {"rent__gross": 2000, "hint": "active"}, {"rent__gross": 3000, "features__pets": "not_allowed", "hint": "active"}) for i in range(n)]
                for r1, r2 in batches:
                    homes, _ = self.pipe.merge(homes, read(self.feed, r1, r2, complete=False), self.feed, now_eval)
                r1e, r2e = self.pair(self.feed, n, {"rent__gross": 2000, "size__area": 700, "hint": "active"},
                                     {"rent__gross": 3100, "size__area": 900, "features__pets": "not_allowed", "hint": "active"})
                homes, _ = self.pipe.merge(homes, read(self.feed, r1e, r2e, complete=False), self.feed, now_eval)

                sb = Shortlist(sources=[self.feed]).shortlist(CITY, p, homes, [], {}, now_eval)["entries"]
                h1_before = next(e for e in sb if e["listing_id"] == homes[0]["id"])
                for replay_rows in ([batches[1][1]], [batches[1][1], batches[1][0]], [batches[1][0], batches[1][1]]):
                    after, ch = self.pipe.merge(homes, read(self.feed, *replay_rows, complete=False), self.feed, now_eval)
                    self.assertEqual((after, ch), (homes, []))
                    sa = Shortlist(sources=[self.feed]).shortlist(CITY, p, after, [], {}, now_eval)["entries"]
                    h1_after = next(e for e in sa if e["listing_id"] == after[0]["id"])
                    self.assertEqual((h1_after["verdict"], h1_after["monthly_cost"], h1_after["gates"]),
                                     (h1_before["verdict"], h1_before["monthly_cost"], h1_before["gates"]))

                # 2C: rent convergence on complete source -> no phantom 3rd listing
                conv, conv_batches = [], [self.pair(self.site, i, {"rent__gross": 2000}, {"rent__gross": 3000}) for i in range(n)]
                for r1, r2 in conv_batches:
                    conv, _ = self.pipe.merge(conv, read(self.site, r1, r2, complete=True), self.site, now_eval)
                conv, _ = self.pipe.merge(conv, read(self.site, *self.pair(self.site, n, {"rent__gross": 3000}, {"rent__gross": 3000}), complete=True), self.site, now_eval)
                conv_after, conv_ch = self.pipe.merge(conv, read(self.site, *conv_batches[1], complete=True), self.site, now_eval)
                self.assertEqual((len(conv_after), conv_after, conv_ch), (2, conv, []))

                # 2D: swapped rents -> original-order replay stays clean
                swap, swap_batches = [], [self.pair(self.feed, i, {"rent__gross": 2000}, {"rent__gross": 3000}) for i in range(n)]
                for r1, r2 in swap_batches:
                    swap, _ = self.pipe.merge(swap, read(self.feed, r1, r2, complete=False), self.feed, now_eval)
                for step, (a, b) in enumerate(((2500, 3000), (2500, 2000), (3000, 2000)), start=n):
                    swap, _ = self.pipe.merge(swap, read(self.feed, *self.pair(self.feed, step, {"rent__gross": a}, {"rent__gross": b}), complete=False), self.feed, now_eval)
                swap_after, swap_ch = self.pipe.merge(swap, read(self.feed, *swap_batches[1], complete=False), self.feed, now_eval)
                self.assertEqual((len(swap_after), swap_after, swap_ch), (2, swap, []))

    def test_nameless_source_key_and_unit_learned_later_replays(self):
        # 2E: nameless without URL, N=102, later gains source_key & changes rent -> replay r1 stays 1 listing
        now_eval = self.at(110)
        reads = [record(self.feed, None, at=self.at(i), key=None, rent__gross=3000) for i in range(102)]
        homes = []
        for r in reads:
            homes, _ = self.pipe.merge(homes, read(self.feed, r, complete=False), self.feed, now_eval)
        homes, _ = self.pipe.merge(homes, read(self.feed, record(self.feed, None, at=self.at(102), key="k1", rent__gross=3000), complete=False), self.feed, now_eval)
        homes, _ = self.pipe.merge(homes, read(self.feed, record(self.feed, None, at=self.at(103), key="k1", rent__gross=3200), complete=False), self.feed, now_eval)
        self.assertEqual(self.pipe.merge(homes, read(self.feed, reads[1], complete=False), self.feed, now_eval), (homes, []))

        # 2F control: consistent source_key + shared URL at N=102, reversed replay
        keyed_homes, keyed_batches = [], []
        for i in range(102):
            r1 = record(self.feed, None, at=self.at(i), key="k1", url=self.URL, rent__gross=2000)
            r2 = record(self.feed, None, at=self.at(i), key="k2", url=self.URL, rent__gross=3000)
            keyed_batches.append((r1, r2))
            keyed_homes, _ = self.pipe.merge(keyed_homes, read(self.feed, r1, r2, complete=False), self.feed, now_eval)
        keyed_homes, _ = self.pipe.merge(
            keyed_homes,
            read(self.feed, record(self.feed, None, at=self.at(102), key="k1", url=self.URL, rent__gross=2100),
                 record(self.feed, None, at=self.at(102), key="k2", url=self.URL, rent__gross=3100), complete=False),
            self.feed, now_eval,
        )
        self.assertEqual(self.pipe.merge(keyed_homes, read(self.feed, keyed_batches[1][1], keyed_batches[1][0], complete=False), self.feed, now_eval), (keyed_homes, []))

    def test_old_unkeyed_reads_follow_a_home_that_later_gained_a_unit(self):
        r0 = record(self.feed, None, at=self.at(0), key=None, rent__gross=3000)
        r1 = record(self.feed, None, at=self.at(1), key=None, rent__gross=3000)
        r2 = record(self.feed, None, at=self.at(2), key="k1", rent__gross=3000)
        r3 = record(self.feed, "4B", at=self.at(3), key="k1", rent__gross=3200)
        h = []
        for r in (r0, r1, r2, r3):
            h, _ = self.pipe.merge(h, read(self.feed, r, complete=False), self.feed, self.at(10))
        self.assertEqual((len(h), h[0]["unit"]), (1, "4B"))
        for old in (r0, r1):
            self.assertEqual(self.pipe.merge(h, read(self.feed, old, complete=False), self.feed, self.at(10)), (h, []))
        # A matching read strictly inside the original run restores just its timestamp.
        middle = record(self.feed, None, at=self.at(0.5), rent__gross=3000)
        restored, changes = self.pipe.merge(h, read(self.feed, middle, complete=False), self.feed, self.at(10))
        expected = copy.deepcopy(h)
        expected[0]["observations"][-1]["earlier_reads"].append(self.at(0.5).isoformat())
        self.assertEqual((restored, changes), (expected, []))
        # Even identical claims outside that run do not identify a numbered home.
        for rent in (3000, 3200):
            brand_new = record(self.feed, None, at=self.at(4), rent__gross=rent)
            h_new, _ = self.pipe.merge(h, read(self.feed, brand_new, complete=False), self.feed, self.at(10))
            self.assertEqual((len(h_new), h_new[1]["unit"]), (2, None))

    def test_csv_export_102_reads_reversed_replay(self):
        exp = user_source("my-exports", "Files you exported", CITY, "user_export")
        pipe = Listings(CITY, [exp])
        now_eval = self.at(110)
        homes = []
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            day1_csv = None
            for i in range(102):
                p = d / f"export-{i}.csv"
                p.write_text(
                    "address,rent,concession,fees,url,observed_at\n"
                    f"1 Pier Street,2000,One month free,50,{self.URL},{self.at(i).isoformat()}\n"
                    f"1 Pier Street,3000,,,{self.URL},{self.at(i).isoformat()}\n",
                    encoding="utf-8",
                )
                if i == 1:
                    day1_csv = p
                homes, _ = pipe.merge(homes, ExportFile(exp).fetch(context(now=now_eval, files=[p])), exp, now_eval)
            p_end = d / "export-end.csv"
            p_end.write_text(
                "address,rent,sqft,url,observed_at\n"
                f"1 Pier Street,2000,700,{self.URL},{self.at(102).isoformat()}\n"
                f"1 Pier Street,3000,900,{self.URL},{self.at(102).isoformat()}\n",
                encoding="utf-8",
            )
            homes, _ = pipe.merge(homes, ExportFile(exp).fetch(context(now=now_eval, files=[p_end])), exp, now_eval)
            lines = day1_csv.read_text(encoding="utf-8").splitlines()
            p_replay = d / "export-1-reversed.csv"
            p_replay.write_text("\n".join([lines[0], lines[2], lines[1]]) + "\n", encoding="utf-8")
            after, ch = pipe.merge(homes, ExportFile(exp).fetch(context(now=now_eval, files=[p_replay])), exp, now_eval)
            self.assertEqual((after, ch), (homes, []))

    def test_same_timestamp_conflicting_claims_and_replays_in_both_orders(self):
        a = record(self.site, "12C", at=self.at(0), rent__gross=3000, rent__concession="One month free", rent__required_fees=50)
        b = record(self.site, "12C", at=self.at(0), rent__gross=3200)
        a["observation"]["id"] += "-a"
        b["observation"]["id"] += "-b"

        for first, second, want_terms in ((a, b, (3200, None, None, None)), (b, a, (3000, None, "One month free", 50))):
            with self.subTest(order=(first["observation"]["id"], second["observation"]["id"])):
                h, _ = self.pipe.merge([], read(self.site, first, complete=False), self.site, self.at(5))
                h, _ = self.pipe.merge(h, read(self.site, second, complete=False), self.site, self.at(5))
                self.assertEqual(self.terms(h[0]), want_terms)
                # Replay in both orders preserves whichever arrival won and changes nothing
                for seq in ([a, b], [b, a]):
                    again, ch = self.pipe.merge(h, read(self.site, *seq, complete=False), self.site, self.at(5))
                    self.assertEqual((again, ch), (h, []))

    def test_reused_observation_id_with_different_payload_or_time_is_not_dropped(self):
        # Same listing, same id, different payload -> updated under disambiguated id, idempotent on replay in both orders
        r0 = record(self.feed, "12C", at=self.at(0), rent__gross=3000)
        r1 = record(self.feed, "12C", at=self.at(1), rent__gross=3200)
        r1["observation"]["id"] = r0["observation"]["id"]
        h, _ = self.pipe.merge([], read(self.feed, r0, complete=False), self.feed, self.at(5))
        h, ch = self.pipe.merge(h, read(self.feed, r1, complete=False), self.feed, self.at(5))
        self.assertEqual((h[0]["rent"]["gross"], len(h[0]["observations"]), [c["type"] for c in ch]), (3200, 2, ["price"]))
        for seq in ([r0, r1], [r1, r0]):
            self.assertEqual(self.pipe.merge(h, read(self.feed, *seq, complete=False), self.feed, self.at(5)), (h, []))

        # Same listing, same id, same payload, newer timestamp -> advances observed_at
        r2 = record(self.feed, "12C", at=self.at(2), rent__gross=3000)
        r2["observation"]["id"] = r0["observation"]["id"]
        h2, _ = self.pipe.merge([], read(self.feed, r0, complete=False), self.feed, self.at(5))
        h2, _ = self.pipe.merge(h2, read(self.feed, r2, complete=False), self.feed, self.at(5))
        self.assertEqual((len(h2[0]["observations"]), h2[0]["observations"][0]["observed_at"]), (1, self.at(2).isoformat()))
        self.assertEqual(self.pipe.merge(h2, read(self.feed, r2, complete=False), self.feed, self.at(5)), (h2, []))

        # Different nameless homes reusing the same observation id with different payloads do not cross-contaminate
        u1 = record(self.feed, None, at=self.at(0), url="https://a.example.com/u1", rent__gross=2000)
        u2 = record(self.feed, None, at=self.at(0), url="https://a.example.com/u2", rent__gross=3000)
        u2["observation"]["id"] = u1["observation"]["id"]
        h3, _ = self.pipe.merge([], read(self.feed, u1, complete=False), self.feed, self.at(5))
        h3, _ = self.pipe.merge(h3, read(self.feed, u2, complete=False), self.feed, self.at(5))
        self.assertEqual([l["rent"]["gross"] for l in h3], [2000, 3000])
        self.assertEqual(self.pipe.merge(h3, read(self.feed, u2, u1, complete=False), self.feed, self.at(5)), (h3, []))

    def test_shared_url_normal_lifecycle_late_batches_and_historical_ambiguity(self):
        # B1: Surviving home after sibling leaves (either second or first) keeps updating without phantoms or reviving the gone home
        for gone_idx, survivor_rents in ((1, (2000, 1950, 1900, 1850, 1800)), (0, (3000, 2950, 2900, 2850, 2800))):
            with self.subTest(gone_idx=gone_idx):
                h, _ = self.pipe.merge([], read(self.site, *self.pair(self.site, 0, {"rent__gross": 2000}, {"rent__gross": 3000}), complete=True), self.site, self.at(0))
                stay = survivor_rents[0]
                for step in (1, 2):
                    r = record(self.site, None, at=self.at(step), url=self.URL, rent__gross=stay)
                    h, _ = self.pipe.merge(h, read(self.site, r, complete=True), self.site, self.at(step))
                self.assertEqual((len(h), h[gone_idx]["status"]), (2, "gone"))
                price_drops = []
                for step, rent in enumerate(survivor_rents[1:], start=3):
                    r = record(self.site, None, at=self.at(step), url=self.URL, rent__gross=rent)
                    h, ch = self.pipe.merge(h, read(self.site, r, complete=True), self.site, self.at(step))
                    price_drops.extend(c["type"] for c in ch)
                self.assertEqual((len(h), h[gone_idx]["status"], h[1 - gone_idx]["rent"]["gross"], price_drops),
                                 (2, "gone", survivor_rents[-1], ["price", "price", "price", "price"]))
                self.assertEqual([p["gross"] for p in h[1 - gone_idx]["price_history"]], list(survivor_rents))

        # B1: Price cut as a third home leaves stays 3 homes (no phantom 4th home) and updates the live candidate
        tri = []
        r0 = [record(self.site, None, at=self.at(0), url=self.URL, rent__gross=x) for x in (2000, 3000, 4000)]
        for i, r in enumerate(r0):
            r["observation"]["id"] += f"-{i}"
        tri, _ = self.pipe.merge(tri, read(self.site, *r0, complete=True), self.site, self.at(0))
        r1 = [record(self.site, None, at=self.at(1), url=self.URL, rent__gross=x) for x in (2000, 2900)]
        for i, r in enumerate(r1):
            r["observation"]["id"] += f"-{i}"
        tri, _ = self.pipe.merge(tri, read(self.site, *r1, complete=True), self.site, self.at(1))
        self.assertEqual((len(tri), [l["rent"]["gross"] for l in tri]), (3, [2000, 2900, 4000]))

        # R1: Full reads keep exact home identity when a sibling is in_contract, rented, missed once, or relisted after gone
        for ended_hint in ("in_contract", "rented"):
            with self.subTest(ended_hint=ended_hint):
                h, _ = self.pipe.merge([], read(self.site, *self.pair(self.site, 0, {"rent__gross": 2000, "hint": ended_hint}, {"rent__gross": 3000, "hint": "active"}), complete=True), self.site, self.at(0))
                for step in range(1, 5):
                    h, _ = self.pipe.merge(h, read(self.site, *self.pair(self.site, step, {"rent__gross": 2000 + step * 50, "hint": ended_hint}, {"rent__gross": 3000, "hint": "active"}), complete=True), self.site, self.at(step))
                self.assertEqual((len(h), [l["status"] for l in h], [l["rent"]["gross"] for l in h]), (2, [ended_hint, "active"], [2200, 3000]))
                # Both rows gain size.area in same order: no swap of statuses or rents
                h_area, ch_area = self.pipe.merge(h, read(self.site, *self.pair(self.site, 5, {"rent__gross": 2200, "size__area": 700, "hint": ended_hint}, {"rent__gross": 3000, "size__area": 900, "hint": "active"}), complete=True), self.site, self.at(5))
                self.assertEqual((len(h_area), [l["status"] for l in h_area], [l["rent"]["gross"] for l in h_area], [l["size"]["area"] for l in h_area]),
                                 (2, [ended_hint, "active"], [2200, 3000], [700, 900]))
                self.assertFalse(any(c["type"] == "price" for c in ch_area))

        # R1: Home 0 missed once, then both return with size.area: no swap, no false price changes
        hm, _ = self.pipe.merge([], read(self.site, *self.pair(self.site, 0, {"rent__gross": 2000}, {"rent__gross": 3000}), complete=True), self.site, self.at(0))
        hm, _ = self.pipe.merge(hm, read(self.site, record(self.site, None, at=self.at(1), url=self.URL, rent__gross=3000), complete=True), self.site, self.at(1))
        self.assertEqual(hm[0]["missed_checks"], 1)
        hm, ch_m = self.pipe.merge(hm, read(self.site, *self.pair(self.site, 2, {"rent__gross": 2000, "size__area": 700}, {"rent__gross": 3000, "size__area": 900}), complete=True), self.site, self.at(2))
        self.assertEqual((len(hm), [l["rent"]["gross"] for l in hm], [l["size"]["area"] for l in hm]), (2, [2000, 3000], [700, 900]))
        self.assertFalse(any(c["type"] == "price" for c in ch_m))

        # R1: Gone home relisted at a new price ahead of its unchanged sibling comes back instead of creating a phantom
        hg, _ = self.pipe.merge([], read(self.site, *self.pair(self.site, 0, {"rent__gross": 2000}, {"rent__gross": 3000}), complete=True), self.site, self.at(0))
        for step in (1, 2):
            hg, _ = self.pipe.merge(hg, read(self.site, record(self.site, None, at=self.at(step), url=self.URL, rent__gross=3000), complete=True), self.site, self.at(step))
        self.assertEqual(hg[0]["status"], "gone")
        hg, ch_g = self.pipe.merge(hg, read(self.site, *self.pair(self.site, 3, {"rent__gross": 2900}, {"rent__gross": 3000}), complete=True), self.site, self.at(3))
        self.assertEqual((len(hg), [l["status"] for l in hg], [l["rent"]["gross"] for l in hg]), (2, ["active", "active"], [2900, 3000]))
        self.assertIn("back", [c["type"] for c in ch_g])

        # B1: Partial feed single-row updates do not grow unbounded phantoms
        partial_homes, _ = self.pipe.merge([], read(self.feed, *self.pair(self.feed, 0, {"rent__gross": 2000}, {"rent__gross": 3000}), complete=False), self.feed, self.at(0))
        for step in range(1, 7):
            r = record(self.feed, None, at=self.at(step), url=self.URL, rent__gross=2000 + step * 50)
            partial_homes, _ = self.pipe.merge(partial_homes, read(self.feed, r, complete=False), self.feed, self.at(step))
        self.assertEqual(len(partial_homes), 2)

        # B2 & R2: Late full batches split the right runs cleanly (including exhaustive 3-batch check where both homes vary)
        for rents_seq in itertools.product(((2000, 3000), (2100, 3000), (2000, 3100), (2100, 3100)), repeat=3):
            seq_batches = [self.pair(self.feed, i, {"rent__gross": a}, {"rent__gross": b}) for i, (a, b) in enumerate(rents_seq)]
            chrono_b = []
            for r1, r2 in seq_batches:
                chrono_b, _ = self.pipe.merge(chrono_b, read(self.feed, r1, r2, complete=False), self.feed, self.at(10))
            for order in itertools.permutations(seq_batches):
                perm_b = []
                for r1, r2 in order:
                    perm_b, _ = self.pipe.merge(perm_b, read(self.feed, r1, r2, complete=False), self.feed, self.at(10))
                self.assertEqual(len(perm_b), 2, rents_seq)
                self.assertEqual([sorted({o["claims"]["rent.gross"] for o in l["observations"]}) for l in perm_b],
                                 [sorted({o["claims"]["rent.gross"] for o in l["observations"]}) for l in chrono_b], rents_seq)
                self.assertEqual([l["rent"]["gross"] for l in perm_b], [l["rent"]["gross"] for l in chrono_b], rents_seq)

        # Ambiguous single-row historical read strictly inside multiple homes' unbroken runs is left out with note (no contamination, no phantom)
        unbroken = []
        for i in (0, 1, 2, 3):
            unbroken, _ = self.pipe.merge(unbroken, read(self.feed, *self.pair(self.feed, i, {"rent__gross": 2000}, {"rent__gross": 3000}), complete=False), self.feed, self.at(5))
        before_hist = copy.deepcopy(unbroken)
        hist = record(self.feed, None, at=self.at(2.5), url=self.URL, rent__gross=2500, features__pets="not_allowed")
        after_hist, ch_hist = self.pipe.merge(unbroken, read(self.feed, hist, complete=False), self.feed, self.at(5))
        self.assertEqual((after_hist, [c["type"] for c in ch_hist]), (before_hist, ["note"]))
        self.assertIn("matches more than one saved home", ch_hist[0]["text"])

        # Corrupted/legacy duplicate unit across two saved listings: left out with note, never silently picks one or marks gone
        dup_unit, _ = self.pipe.merge([], read(self.site, record(self.site, "12C", at=self.at(0), rent__gross=3000)), self.site, self.at(5))
        second = copy.deepcopy(dup_unit[0])
        second["id"] = "tower-12c-dup"
        dup_unit.append(second)
        kept, ch = self.pipe.merge(dup_unit, read(self.site, record(self.site, "12C", at=self.at(1), rent__gross=3100), complete=True), self.site, self.at(5))
        self.assertEqual((kept, [c["type"] for c in ch]), (dup_unit, ["note"]))
        self.assertIn("more than one saved home has unit", ch[0]["text"])

    def test_repeated_source_keys_and_identical_csv_rows_remain_consistent(self):
        # B3a: Repeated floor-plan source_key in one read continues tracking both homes
        def plan_pair(k, a, b):
            r1 = record(self.site, None, at=self.at(k), key="plan-a", rent__gross=a)
            r2 = record(self.site, None, at=self.at(k), key="plan-a", rent__gross=b)
            r1["observation"]["id"] += "-0"
            r2["observation"]["id"] += "-1"
            return r1, r2
        h, _ = self.pipe.merge([], read(self.site, *plan_pair(0, 2000, 3000), complete=True), self.site, self.at(0))
        h, ch = self.pipe.merge(h, read(self.site, *plan_pair(1, 2100, 3100), complete=True), self.site, self.at(1))
        self.assertEqual((len(h), [l["rent"]["gross"] for l in h]), (2, [2100, 3100]))
        self.assertFalse(any(c["type"] == "note" for c in ch))

        # B3b: Nameless k1 + k1 later attached to official 4B still tracks the nameless home when unit is omitted again
        mix = []
        mix, _ = self.pipe.merge(mix, read(self.feed, record(self.feed, None, at=self.at(0), key="k1", rent__gross=2800), complete=False), self.feed, self.at(0))
        mix, _ = self.pipe.merge(mix, read(self.site, record(self.site, "4B", at=self.at(0), rent__gross=3000), complete=False), self.site, self.at(0))
        mix, _ = self.pipe.merge(mix, read(self.feed, record(self.feed, "4B", at=self.at(1), key="k1", rent__gross=3000), complete=False), self.feed, self.at(1))
        mix, ch2 = self.pipe.merge(mix, read(self.feed, record(self.feed, None, at=self.at(2), key="k1", rent__gross=2700), complete=False), self.feed, self.at(2))
        self.assertEqual((len(mix), mix[0]["rent"]["gross"], mix[1]["rent"]["gross"]), (2, 2700, 3000))
        self.assertFalse(any(c["type"] == "note" for c in ch2))

        # B4: Identical rows in one CSV produce a consistent count across repeated dated imports and replays
        exp = user_source("dup-csv", "Files you exported", CITY, "user_export")
        pipe = Listings(CITY, [exp])
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            files, homes = [], []
            for day in (0, 1, 2):
                p = d / f"dup-{day}.csv"
                p.write_text(
                    "address,rent,url,observed_at\n"
                    f"1 Pier Street,2000,{self.URL},{self.at(day).isoformat()}\n"
                    f"1 Pier Street,2000,{self.URL},{self.at(day).isoformat()}\n",
                    encoding="utf-8",
                )
                files.append(p)
                homes, ch = pipe.merge(homes, ExportFile(exp).fetch(context(now=self.at(10), files=[p])), exp, self.at(10))
                self.assertEqual(len(homes), 2, day)
                if day > 0:
                    self.assertFalse(any(c["type"] == "new" for c in ch), day)
            again, ch_rep = pipe.merge(homes, ExportFile(exp).fetch(context(now=self.at(10), files=[files[0]])), exp, self.at(10))
            self.assertEqual((again, ch_rep), (homes, []))

    def test_legacy_truncated_listings_behave_conservatively(self):
        now_eval = self.at(110)
        # 1. Single-read legacy listing without earlier_reads still merges cleanly
        single, _ = self.pipe.merge([], read(self.site, record(self.site, "12C", at=self.at(0), rent__gross=3000)), self.site, now_eval)
        self.assertNotIn("earlier_reads", single[0]["observations"][0])
        self.assertEqual(self.pipe.merge(single, read(self.site, record(self.site, "12C", at=self.at(0), rent__gross=3000)), self.site, now_eval), (single, []))

        # 2. Legacy truncated shared-URL runs: unambiguous replay leaves H1 untouched, records t_1 back onto H2 with 0 changes, and is idempotent thereafter
        homes, batches = [], [self.pair(self.feed, i, {"rent__gross": 2000}, {"rent__gross": 3000, "features__pets": "not_allowed"}) for i in range(102)]
        for r1, r2 in batches:
            homes, _ = self.pipe.merge(homes, read(self.feed, r1, r2, complete=False), self.feed, now_eval)
        homes, _ = self.pipe.merge(homes, read(self.feed, *self.pair(self.feed, 102, {"rent__gross": 2000}, {"rent__gross": 3100, "features__pets": "not_allowed"}), complete=False), self.feed, now_eval)
        legacy = self.truncate_legacy(homes)
        self.assertNotIn(self.at(1), _reads(legacy[1]["observations"][1]))
        after1, ch1 = self.pipe.merge(legacy, read(self.feed, batches[1][1], complete=False), self.feed, now_eval)
        self.assertEqual((len(after1), ch1, after1[0]), (2, [], legacy[0]))
        self.assertIn(self.at(1), _reads(after1[1]["observations"][1]))
        after2, ch2 = self.pipe.merge(after1, read(self.feed, batches[1][1], complete=False), self.feed, now_eval)
        self.assertEqual((after2, ch2), (after1, []))

        # 3. Ambiguous single-row replay against two identical legacy truncated runs: left out with note, no silent reassignment or mutation
        ident, ident_batches = [], [self.pair(self.feed, i, {"rent__gross": 2000}, {"rent__gross": 2000}) for i in range(102)]
        for r1, r2 in ident_batches:
            ident, _ = self.pipe.merge(ident, read(self.feed, r1, r2, complete=False), self.feed, now_eval)
        ident, _ = self.pipe.merge(ident, read(self.feed, *self.pair(self.feed, 102, {"rent__gross": 2100}, {"rent__gross": 2200}), complete=False), self.feed, now_eval)
        legacy_ident = self.truncate_legacy(ident)
        ambig_after, ambig_ch = self.pipe.merge(legacy_ident, read(self.feed, ident_batches[1][0], complete=False), self.feed, now_eval)
        self.assertEqual((ambig_after, [c["type"] for c in ambig_ch]), (legacy_ident, ["note"]))
        self.assertIn("matches more than one saved home", ambig_ch[0]["text"])

        # 4. Already-evicted gap in a legacy truncated run: late split cannot fabricate dropped t_1, so unprovable offer lapses conservatively
        reads = [(self.site, record(self.site, at=self.at(i), rent__gross=3000)) for i in range(102)]
        offer_rec = (self.typed, record(self.typed, at=self.at(1.5), rent__gross=None, rent__concession="One month free", rent__required_fees=50))
        leg_named = []
        for src, rec in [*reads, offer_rec]:
            leg_named, _ = self.pipe.merge(leg_named, read(src, rec, complete=False), src, now_eval)
        leg_named = self.truncate_legacy(leg_named)
        leg_split, _ = self.pipe.merge(leg_named, read(self.site, record(self.site, at=self.at(0.5), rent__gross=3200), complete=False), self.site, now_eval)
        self.assertEqual(self.terms(leg_split[0]), (3000, None, None, None))
        self.assertIn("rent.concession", lapsed_terms(leg_split[0]))

        # 5. Documented legacy limit (N1): on an already-capped run missing t_1, a correction at t_1 followed by replaying
        # evicted r_1 cannot distinguish a pre-correction replay from a newer same-timestamp correction at t_1.
        corr_t1 = record(self.site, at=self.at(1), rent__gross=3200)
        corr_t1["observation"]["id"] += "-corr"
        stale_offer = (self.typed, record(self.typed, at=self.at(1.5), rent__gross=None, rent__concession="Stale 3200 offer", rent__required_fees=75))
        leg_1d = []
        for src, rec in [*reads, stale_offer]:
            leg_1d, _ = self.pipe.merge(leg_1d, read(src, rec, complete=False), src, now_eval)
        leg_1d = self.truncate_legacy(leg_1d)
        leg_1d, _ = self.pipe.merge(leg_1d, read(self.site, corr_t1, complete=False), self.site, now_eval)
        self.assertEqual(self.terms(leg_1d[0]), (3000, None, None, None))
        leg_1d_replayed, _ = self.pipe.merge(leg_1d, read(self.site, reads[1][1], complete=False), self.site, now_eval)
        self.assertEqual(self.terms(leg_1d_replayed[0]), (3000, None, "Stale 3200 offer", 75))
