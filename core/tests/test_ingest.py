import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from aptsearch import contracts
from aptsearch.ports import NeedsSetup, SourceError
from core import ExportFile, manual_entry, user_source
from core import text
from core.tests.support import CITY, NOW, SAMPLE, context, example, export


class Values(unittest.TestCase):
    def test_money(self):
        for raw, want in (("$3,200", 3200), ("3200.50", 3200.5), ("$3.2k", 3200), ("USD 3200 / month", 3200), ("2,950/mo", 2950), ("", None), ("Call for price", None),
                          (0, None), ("0", None)):
            self.assertEqual(text.money(raw, "USD"), (want, None), raw)
        for raw in ("$650/week", "£1,900", "EUR 900", "$2,100 - $2,500", "from 2000", "1200 pw", "about 3000", "$50 per night"):
            value, problem = text.money(raw, "USD")
            self.assertIsNone(value, raw)
            self.assertTrue(problem, raw)
        self.assertEqual(text.money("1.250,50 €", "EUR"), (1250.5, None))
        self.assertEqual(text.money("1 250 €", "EUR"), (1250, None))

    def test_separators_follow_the_locale(self):
        for raw, locale, want in (("1.250", "de-DE", 1250), ("1.250", "en-US", 1.25), ("916.667", "en-US", 916.667), ("1,250", "en-US", 1250), ("1.250,50", "en-US", 1250.5),
                                  ("1,250.50", "de-DE", 1250.5), ("12,5", "en-US", 12.5), ("1.234.567", "en-US", 1234567), ("1,25,3", "en-US", None), ("9" * 400, "en-US", None)):
            self.assertEqual(text.number(raw, locale), want, (raw, locale))
        self.assertEqual(text.money(916.667, "USD"), (916.667, None))
        self.assertEqual(text.area(92.903, "sqm"), (92.903, None))

    def test_a_stated_zero_fee_is_an_answer_and_a_blank_is_not(self):
        self.assertEqual(text.fees("0", "USD"), (0, None))
        self.assertEqual(text.fees("", "USD"), (None, None))

    def test_features_are_never_guessed_from_an_unclear_word(self):
        def read(name, raw):
            return text.feature(name, raw, contracts.schema("common")["$defs"]["claims"]["properties"][f"features.{name}"]["enum"])
        for name, raw, want in (("outdoor", "Juliet balcony", "private"), ("outdoor", "Shared roof terrace", "shared"), ("outdoor", "No", "none"), ("laundry", "W/D in unit", "in_unit"),
                                ("laundry", "laundry room", "building"), ("pets", "Cats only", "limited"), ("pets", "no pets", "not_allowed"), ("elevator", "yes", "yes"),
                                ("furnished", "Unfurnished", "no"), ("view", "river", "yes"), ("cooling", "Central air", "central")):
            self.assertEqual(read(name, raw), (want, None), raw)
        for name, raw in (("laundry", "yes"), ("outdoor", "no balcony"), ("outdoor", "yes"), ("laundry", "washer hookups"), ("laundry", "not in unit"), ("pets", "ask landlord"), ("parking", "yes"), ("outdoor", "private roof deck"),
                          ("parking", "garage $200/month, free bike storage"), ("parking", "free street parking"), ("view", "overlooks parking lot"), ("view", "seasonal"),
                          ("cooling", "central heating"), ("cooling", "wall heater"), ("laundry", "Some units have in-unit laundry"), ("laundry", "in-unit or in building")):
            value, problem = read(name, raw)
            self.assertIsNone(value, raw)
            self.assertTrue(problem, raw)

    def test_dates_follow_the_city(self):
        self.assertEqual(text.day("02/01/2030", "en-US"), ("2030-02-01", None))
        self.assertEqual(text.day("02/01/2030", "en-GB"), ("2030-01-02", None))
        self.assertEqual(text.day("01.02.2030", "de-DE"), ("2030-02-01", None))
        self.assertIsNone(text.day("Feb 1")[0])
        self.assertIsNone(text.day("2030-02-31")[0])
        self.assertIsNone(text.day("2030-03-01 or 2030-04-01")[0])
        self.assertEqual(text.availability("Available now"), ("now", None))

    def test_units_and_addresses(self):
        self.assertEqual({text.unit_key(u) for u in ("Apt 4B", "#4b", "4B", "04b", "Unit #4-B")}, {"4b"})
        self.assertNotEqual(text.unit_key("3B"), text.unit_key("3C"))
        self.assertNotEqual(text.unit_key("1-2"), text.unit_key("12"))
        self.assertEqual(text.split_address("12 Elm Street Apt 4B, Harbor City"), ("12 Elm Street, Harbor City", "4B"))
        self.assertEqual(text.split_address("12 Elm Street, Unit 4B"), ("12 Elm Street", "4B"))
        self.assertTrue(text.same_address("12 N. Elm St", "12 North Elm Street, Harbor City"))
        self.assertTrue(text.same_address("Lindenstr. 5", "Lindenstraße 5"))
        self.assertFalse(text.same_address("12 Elm St, Eastport", "12 Elm St, Westport"))
        self.assertFalse(text.same_address("12 Elm St", "12 Elm Ave"))
        self.assertTrue(text.same_address("12 Elm St, Harbor City 00001", "12 Elm Street, Harbor City"))
        for a, b in (("12, rue de la Paix, Paris", "12, rue Cler, Paris"), ("Flat 3, 12 High Street, London", "Flat 3, 9 Low Road, London"),
                     ("The Willows, 5 Elm Road", "The Willows, 9 Oak Road"), ("100 Broadway, Brooklyn, NY", "100 Broadway, New York, NY"),
                     ("5 Oak St, Springfield, USA", "5 Oak St, Riverton, USA"), ("5 Oak St, Riverton 11111", "5 Oak St, Riverton 22222")):
            self.assertFalse(text.same_address(a, b), a)
        self.assertEqual(text.split_address("1200 Rue Ste Catherine, Montreal")[1], None)
        self.assertEqual(text.split_address("12 Apartment Row")[1], None)
        self.assertNotEqual(text.unit_key("5А"), text.unit_key("5Б"))

    def test_ids_are_valid_and_distinct_without_latin_letters(self):
        ids = {text.make_id(x) for x in ("улица 5", "проспект 5", "5", "a" * 300, "a" * 301)}
        self.assertEqual(len(ids), 5)
        self.assertTrue(all(len(i) <= 120 for i in ids))


class Exports(unittest.TestCase):
    def fetch(self, body, name="homes.csv", exported_at="2030-01-09", mapping=None, city=CITY, src=None):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / name
            path.write_bytes(body if isinstance(body, bytes) else body.encode())
            return ExportFile(src or export(), exported_at, mapping).fetch(context(files=[path], city=city))

    def test_the_sample_reads_and_says_what_it_could_not(self):
        out = ExportFile(export()).fetch(context(files=[SAMPLE / "saved-homes.csv"]))
        self.assertEqual(len(out.records), 4)
        self.assertFalse(out.complete)
        for r in out.records:
            contracts.require("source-record", r)
        first, second, third, _ = (r["observation"]["claims"] for r in out.records)
        self.assertEqual((first["unit"], first["rent.gross"], first["features.outdoor"]), ("12C", 3200, "private"))
        self.assertEqual(first["feature_details.outdoor"], "Juliet balcony")
        self.assertEqual(second["unit"], "5")
        self.assertNotIn("features.laundry", second)
        self.assertNotIn("features.pets", second)
        self.assertNotIn("rent.gross", third)
        self.assertTrue(any("no address" in s for s in out.skipped))

    def test_an_export_needs_a_date_and_never_borrows_todays(self):
        with self.assertRaises(NeedsSetup):
            self.fetch("address,unit,rent\n1 Pier St,1,3000\n", exported_at=None)
        out = self.fetch("address,unit,rent\n1 Pier St,1,3000\n")
        self.assertEqual(out.records[0]["observation"]["observed_at"], "2030-01-09T00:00:00-02:00")

    def test_rows_from_the_future_are_refused(self):
        out = self.fetch("address,unit,rent,last seen\n1 Pier St,1,3000,2031-01-01\n")
        self.assertEqual(out.records, [])
        self.assertIn("future", out.skipped[0])

    def test_other_languages_need_only_a_mapping(self):
        city = example("lindenstadt", "city")
        mapping = {"Adresse": "building.address", "Whg": "unit", "Miete": "rent.gross", "Zimmer": None, "Fläche": "size.area", "Frei ab": "available_from", "Gesehen": "observed_at"}
        src = user_source("heimliste", "Heimliste", city)
        out = self.fetch((SAMPLE / "heimliste.csv").read_bytes(), mapping=mapping, city=city, src=src)
        claims = out.records[0]["observation"]["claims"]
        self.assertEqual((claims["rent.gross"], claims["size.area"], claims["available_from"]), (1250.5, 64, "2030-02-01"))
        self.assertEqual(out.skipped, [])

    def test_unused_columns_are_named(self):
        self.assertIn("Vibe", self.fetch("address,Vibe\n1 Pier St,good\n").skipped[-1])

    def test_bad_files_fail_as_a_check(self):
        for body, name in ((b"\xff\xfe\x00bad", "a.csv"), ("{not json", "a.json"), ('{"a": 1}', "a.json"), ("rent,rent\n1,2\n", "a.csv")):
            with self.assertRaises(SourceError):
                self.fetch(body, name)

    def test_json_exports(self):
        rows = [{"building.address": "1 Pier St", "unit": "2", "rent": 2500, "pets": None}, "nonsense"]
        out = self.fetch(json.dumps(rows), "a.json")
        self.assertEqual(len(out.records), 1)
        self.assertEqual(len(out.skipped), 1)

    def test_odd_cells_become_questions(self):
        out = self.fetch(json.dumps([{"address": {"street": "1 Pier Street"}, "rent": 2000}, {"address": "1 Pier Street", "unit": "2", "rent": [1], "building.location": "x"}]), "a.json")
        self.assertEqual(len(out.records), 1)
        self.assertNotIn("rent.gross", out.records[0]["observation"]["claims"])
        self.assertEqual(self.fetch("address\tunit\trent\tbeds\n1 Pier Street\t2000\t2\n", "homes.tsv").records, [])

    def test_link_only_sources_cannot_be_imported(self):
        portal = next(s for s in example("harbor-city", "sources") if s["access"]["method"] == "link_only")
        with self.assertRaises(SourceError):
            self.fetch("address\n1 Pier St\n", src=portal)


class ByHand(unittest.TestCase):
    def setUp(self):
        self.source = user_source("typed-in", "Added by hand", CITY, "manual_entry")

    def test_common_names_work(self):
        out = manual_entry({"address": "1 Pier St #9", "rent": "$2,900", "beds": "studio"}, self.source, CITY, NOW)
        o = out.records[0]["observation"]
        self.assertEqual((o["method"], o["claims"]["unit"], o["claims"]["size.bedrooms"]), ("manual_entry", "9", 0))
        self.assertEqual(o["observed_at"], "2030-01-10T09:00:00-02:00")

    def test_mistakes_come_back_to_the_person(self):
        for fields, seen in (({"rent": 2900}, None), ({"address": "1 Pier St", "rent": "cheap"}, None), ({"address": "1 Pier St", "color": "red"}, None),
                             ({"address": "1 Pier St"}, (NOW + timedelta(days=2)).isoformat())):
            with self.assertRaises(ValueError):
                manual_entry(fields, self.source, CITY, NOW, seen)
