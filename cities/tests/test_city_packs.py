"""python3 -B -m unittest discover -s cities/tests -t .

Offline checks for every city pack under cities/. No network is used.
"""
import importlib.util
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CITIES = ROOT / "cities"
sys.path[:0] = [str(ROOT), str(ROOT / "starter")]
sys.dont_write_bytecode = True

from aptsearch import contracts  # noqa: E402
from starter_app import checks  # noqa: E402


def pack_folders():
    return sorted(p.parent for p in CITIES.glob("*/city.json"))


def load_local_pack_module():
    path = CITIES / "new-york-city" / "local_pack.py"
    spec = importlib.util.spec_from_file_location("nyc_local_pack", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, list):
        for item in node:
            yield from strings(item)
    elif isinstance(node, dict):
        for item in node.values():
            yield from strings(item)


def urls_in(text):
    return [u.rstrip(".,);:") for u in re.findall(r"https://[^\s\"'<>]+", text)]


class CityPacks(unittest.TestCase):
    def test_at_least_one_real_pack_exists(self):
        folders = pack_folders()
        self.assertIn(CITIES / "new-york-city", folders)

    def test_every_pack_has_required_files(self):
        for folder in pack_folders():
            with self.subTest(folder.name):
                self.assertTrue((folder / "city.json").is_file())
                self.assertTrue((folder / "sources.json").is_file())
                self.assertTrue((folder / "README.md").is_file())
                self.assertGreater((folder / "README.md").stat().st_size, 200)

    def test_city_and_sources_pass_contracts(self):
        for folder in pack_folders():
            with self.subTest(folder.name):
                city = contracts.read(folder / "city.json")
                contracts.require("city", city)
                sources = contracts.read(folder / "sources.json")
                self.assertIsInstance(sources, list)
                self.assertGreater(len(sources), 0)
                for source in sources:
                    contracts.require("source", source)
                self.assertEqual(contracts.check_bundle(folder), [])

    def test_cross_references(self):
        for folder in pack_folders():
            with self.subTest(folder.name):
                city = contracts.read(folder / "city.json")
                sources = contracts.read(folder / "sources.json")
                source_ids = [s["id"] for s in sources]
                self.assertEqual(len(source_ids), len(set(source_ids)))
                for source in sources:
                    self.assertIn(city["id"], source["city_ids"])
                    if source["coverage"]["complete"]:
                        self.assertTrue(source["coverage"]["building_ids"])
                for dataset in city["datasets"]:
                    path = dataset["path"]
                    if path is None:
                        continue
                    target = (folder / path).resolve()
                    self.assertTrue(target.is_file(), f"{dataset['id']} path does not exist")
                    self.assertIn(folder.resolve(), target.parents)

    def test_dataset_metadata_is_complete(self):
        for folder in pack_folders():
            with self.subTest(folder.name):
                city = contracts.read(folder / "city.json")
                for dataset in city["datasets"]:
                    self.assertTrue(dataset["license"].strip(), dataset["id"])
                    self.assertTrue(dataset["as_of"], dataset["id"])
                    self.assertTrue(dataset["attribution"], dataset["id"])
                    if dataset["kind"] == "timetable":
                        self.assertTrue(dataset["valid_until"] is None or re.fullmatch(r"\d{4}-\d\d-\d\d", dataset["valid_until"]))

    def test_automated_sources_are_cleared(self):
        for folder in pack_folders():
            with self.subTest(folder.name):
                for source in contracts.read(folder / "sources.json"):
                    access = source["access"]
                    if not access["automated"]:
                        continue
                    self.assertIn(access["method"], contracts.AUTOMATED, source["id"])
                    self.assertEqual(access["permission"], "permitted", source["id"])
                    self.assertIsNotNone(access["docs_url"], source["id"])
                    self.assertIsNotNone(access["terms_url"], source["id"])
                    self.assertIsNotNone(access["reviewed_on"], source["id"])
                    self.assertIsNotNone(source["limits"]["min_interval_minutes"], source["id"])

    def test_urls_in_metadata_come_from_the_source_directory(self):
        """Every public URL in a pack is traceable to the checked source notes."""
        for folder in pack_folders():
            notes = ROOT / "docs" / "sources" / folder.name
            if not notes.is_dir():
                continue
            with self.subTest(folder.name):
                text = "\n".join(p.read_text(encoding="utf-8") for p in sorted(notes.glob("*.md")))
                for name in ("city.json", "sources.json"):
                    doc = contracts.read(folder / name)
                    for value in strings(doc):
                        for url in urls_in(value):
                            self.assertIn(url, text, f"{folder.name}/{name}: {url}")

    def test_no_private_data_or_binaries_in_packs(self):
        forbidden = ["/" + "Users/", "/" + "home/", ".local-research", "workspace/searches", "APTSEARCH_WORKSPACE"]
        email = re.compile(r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}")
        phone = re.compile(r"\b\d{3}-\d{3}-\d{4}\b")
        allowed = {".json", ".md", ".py"}
        for folder in pack_folders():
            for path in sorted(folder.rglob("*")):
                if not path.is_file() or "__pycache__" in path.parts:
                    continue
                with self.subTest(str(path.relative_to(CITIES))):
                    self.assertIn(path.suffix, allowed)
                    self.assertLess(path.stat().st_size, 200_000)
                    text = path.read_text(encoding="utf-8")
                    for marker in forbidden:
                        self.assertNotIn(marker, text)
                    self.assertEqual(email.findall(text), [])
                    self.assertEqual(phone.findall(text), [])


class NewYorkCity(unittest.TestCase):
    folder = CITIES / "new-york-city"

    def setUp(self):
        self.city = contracts.read(self.folder / "city.json")
        self.sources = contracts.read(self.folder / "sources.json")
        self.by_id = {s["id"]: s for s in self.sources}

    def test_identity_and_geography(self):
        self.assertEqual(self.city["id"], "new-york-city")
        self.assertFalse(self.city["synthetic"])
        self.assertEqual(self.city["country"], "US")
        self.assertEqual(self.city["timezone"], "America/New_York")
        self.assertEqual(self.city["currency"], "USD")
        self.assertEqual(self.city["area_unit"], "sqft")
        bounds, center = self.city["bounds"], self.city["center"]
        self.assertTrue(bounds["south"] <= center["lat"] <= bounds["north"])
        self.assertTrue(bounds["west"] <= center["lng"] <= bounds["east"])
        for place in [*self.city["neighborhoods"], *self.city["landmarks"]]:
            self.assertTrue(bounds["south"] <= place["location"]["lat"] <= bounds["north"], place["id"])
            self.assertTrue(bounds["west"] <= place["location"]["lng"] <= bounds["east"], place["id"])
        self.assertEqual({n["id"] for n in self.city["neighborhoods"]},
                         {"manhattan", "brooklyn", "queens", "bronx", "staten-island"})
        self.assertTrue({"walk", "bike", "bikeshare", "subway", "rail", "bus", "ferry"} <= set(self.city["travel_modes"]))

    def test_dataset_paths_are_local_only_in_the_shared_pack(self):
        self.assertTrue(all(d["path"] is None for d in self.city["datasets"]))
        kinds = {d["kind"] for d in self.city["datasets"]}
        self.assertTrue({"building_footprints", "street_graph", "timetable"} <= kinds)

    def test_listing_portals_are_never_automated(self):
        manual = {
            "streeteasy", "zillow", "apartments-com", "realtor-com", "listings-project",
            "craigslist-new-york", "tf-cornerstone",
        }
        for source_id in manual:
            with self.subTest(source_id):
                source = self.by_id[source_id]
                self.assertFalse(source["access"]["automated"])
                self.assertEqual(source["access"]["method"], "link_only")
                self.assertEqual(source["access"]["permission"], "not_permitted")
                self.assertIsNotNone(source["access"]["terms_url"])
        for source_id in ("leasebreak", "two-trees", "related-rentals", "housing-connect"):
            with self.subTest(source_id):
                source = self.by_id[source_id]
                self.assertFalse(source["access"]["automated"])
                self.assertEqual(source["access"]["permission"], "unclear")

    def test_conditional_sources_stay_off(self):
        for source_id in ("rentcast", "rebny-rls", "engrain-sightmap", "yardi-rentcafe",
                          "mta-bus-time", "mta-elevator-escalator", "google-routes"):
            with self.subTest(source_id):
                source = self.by_id[source_id]
                self.assertFalse(source["access"]["automated"])
                self.assertEqual(source["access"]["permission"], "permission_required")

    def test_review_dates_match_the_source_notes(self):
        for source in self.sources:
            self.assertEqual(source["access"]["reviewed_on"], "2026-12-31", source["id"])

    def test_rental_notes_are_dated_and_linked(self):
        self.assertGreaterEqual(len(self.city["rental_notes"]), 3)
        for note in self.city["rental_notes"]:
            self.assertIn("2026-12-31", note)
            self.assertIn("https://", note)

    def test_starter_checks_discovers_the_pack(self):
        with tempfile.TemporaryDirectory() as temp:
            found = checks.city_packs(temp)
            self.assertIn("new-york-city", found)
            folder, city = found["new-york-city"]
            self.assertEqual(folder.resolve(), self.folder.resolve())
            self.assertFalse(city["synthetic"])
            self.assertEqual(found["new-york-city"][1]["name"], "New York City")

    def test_workspace_override_wins(self):
        with tempfile.TemporaryDirectory() as temp:
            override = Path(temp) / "cities" / "new-york-city"
            override.mkdir(parents=True)
            changed = dict(self.city, name="New York City (local override)")
            (override / "city.json").write_text(json.dumps(changed), encoding="utf-8")
            found = checks.city_packs(temp)
            self.assertEqual(found["new-york-city"][0].resolve(), override.resolve())
            self.assertEqual(found["new-york-city"][1]["name"], "New York City (local override)")


class LocalPack(unittest.TestCase):
    def setUp(self):
        self.mod = load_local_pack_module()
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.temp)
        self.out = self.temp / "cities" / "new-york-city"

    def test_register_local_datasets_offline(self):
        self.out.mkdir(parents=True)
        (self.out / "footprints.geojson").write_text('{"type": "FeatureCollection", "features": []}', encoding="utf-8")
        (self.out / "subway.zip").write_bytes(b"PK\x05\x06" + b"\x00" * 18)
        city = self.mod.register(self.out, [("building-footprints", "footprints.geojson"),
                                             ("mta-subway-timetable", "subway.zip")],
                                 [("mta-subway-timetable", "2027-03-31")])
        contracts.require("city", city)
        by_id = {d["id"]: d for d in city["datasets"]}
        self.assertEqual(by_id["building-footprints"]["path"], "footprints.geojson")
        self.assertEqual(by_id["mta-subway-timetable"]["path"], "subway.zip")
        self.assertEqual(by_id["mta-subway-timetable"]["valid_until"], "2027-03-31")
        self.assertIsNone(by_id["pluto"]["path"])
        self.assertTrue((self.out / "sources.json").is_file())
        self.assertEqual(contracts.check_bundle(self.out), [])

    def test_register_keeps_previous_registrations(self):
        self.out.mkdir(parents=True)
        (self.out / "a.geojson").write_text("{}", encoding="utf-8")
        (self.out / "b.zip").write_bytes(b"PK")
        self.mod.register(self.out, [("building-footprints", "a.geojson")])
        city = self.mod.register(self.out, [("mta-subway-timetable", "b.zip")])
        by_id = {d["id"]: d for d in city["datasets"]}
        self.assertEqual(by_id["building-footprints"]["path"], "a.geojson")
        self.assertEqual(by_id["mta-subway-timetable"]["path"], "b.zip")

    def test_register_refuses_bad_input(self):
        self.out.mkdir(parents=True)
        (self.out / "a.geojson").write_text("{}", encoding="utf-8")
        outside = self.temp / "outside.geojson"
        outside.write_text("{}", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.mod.register(CITIES / "new-york-city")
        with self.assertRaises(ValueError):
            self.mod.register(self.out, [("no-such-dataset", "a.geojson")])
        with self.assertRaises(ValueError):
            self.mod.register(self.out, [("building-footprints", str(outside))])
        with self.assertRaises(ValueError):
            self.mod.register(self.out, [("building-footprints", "../outside.geojson")])
        with self.assertRaises(ValueError):
            self.mod.register(self.out, [("building-footprints", "missing.geojson")])
        with self.assertRaises(ValueError):
            self.mod.register(self.out, [("building-footprints", "a.geojson")],
                              [("building-footprints", "2027-03-31")])
        with self.assertRaises(ValueError):
            self.mod.register(self.out, [("building-footprints", "a.geojson")],
                              [("mta-subway-timetable", "not-a-date")])
        self.assertFalse((self.out / "city.json").exists())


if __name__ == "__main__":
    unittest.main()
