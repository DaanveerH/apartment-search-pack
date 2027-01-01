"""Run with: python3 -m unittest discover -s tests/contracts"""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from aptsearch import contracts, rules, workspace  # noqa: E402

EXAMPLES = ROOT / "examples"
HARBOR = contracts.load_bundle(EXAMPLES / "harbor-city")


def example(name, i=0):
    doc = copy.deepcopy(HARBOR[name])
    return doc[i] if isinstance(doc, list) else doc


def put(doc, path, value):
    *way, last = path
    for step in way:
        doc = doc[step]
    doc[last] = value


class Schemas(unittest.TestCase):
    def test_every_part_of_every_schema_is_understood(self):
        def visit(node, name):
            unknown = set(node) - contracts.NOTES - contracts.RULES
            self.assertFalse(unknown, f"{name}: {unknown}")
            if "$ref" in node:
                contracts._resolve(node["$ref"], name)
            if node.get("type") == "object" and "properties" in node:
                self.assertIs(node.get("additionalProperties"), False, f"{name}: open object")
                self.assertLessEqual(set(node["required"]), set(node["properties"]), name)
            inner = [*node.get("properties", {}).values(), *node.get("$defs", {}).values(), *node.get("anyOf", ())]
            inner += [node[k] for k in ("items", "additionalProperties") if isinstance(node.get(k), dict)]
            for child in inner:
                visit(child, name)
        for name in [*contracts.names(), "common"]:
            with self.subTest(name):
                visit(contracts.schema(name), name)

    def test_every_contract_has_an_example_and_its_own_rules(self):
        self.assertEqual({contracts.BUNDLE[k][0] for k in HARBOR}, set(contracts.names()))
        self.assertEqual(set(contracts.SEMANTIC), set(contracts.names()))

    def test_every_claim_is_a_listing_field(self):
        """A claim the listing has no place for would be lost in the merge."""
        listing = contracts.schema("listing")
        for path in contracts.claimable():
            node = listing
            for step in path.split("."):
                self.assertIn(step, node["properties"], path)
                node = node["properties"][step]

    def test_feature_values_agree_between_claims_and_listings(self):
        claims = contracts.schema("common")["$defs"]["claims"]["properties"]
        features = contracts.schema("listing")["properties"]["features"]["properties"]
        self.assertEqual(set(contracts.schema("listing")["properties"]["feature_details"]["properties"]), set(features))
        self.assertEqual({k: v["enum"][:-1] for k, v in features.items()},
                         {k.removeprefix("features."): v["enum"] for k, v in claims.items() if k.startswith("features.")})
        self.assertEqual(set(contracts.schema("preferences")["properties"]["wants"]["items"]["properties"]["feature"]["enum"]), set(features))

    def test_an_unsupported_keyword_is_refused(self):
        with self.assertRaises(ValueError):
            contracts._walk({"multipleOf": 2}, 4, "", "listing", [])


class Examples(unittest.TestCase):
    def test_bundles_are_valid(self):
        folders = [p for p in EXAMPLES.iterdir() if p.is_dir()]
        self.assertGreaterEqual(len(folders), 2)
        for folder in folders:
            with self.subTest(folder.name):
                self.assertEqual(contracts.check_bundle(folder), [])
                self.assertTrue(contracts.read(folder / "city.json")["synthetic"])

    def test_the_shortlist_follows_the_shared_rules(self):
        prefs = HARBOR["preferences"]
        homes = {l["id"]: l for l in HARBOR["listings"]}
        trips = {(c["building_id"], c["destination_id"]): c for c in HARBOR["commutes"]}
        clinic = prefs["destinations"][0]
        for e in HARBOR["shortlist"]["entries"]:
            home, gates = homes[e["listing_id"]], {g["key"]: g["result"] for g in e["gates"]}
            with self.subTest(e["listing_id"]):
                self.assertEqual(e["monthly_cost"], rules.monthly_cost(home, prefs["budget"]))
                self.assertIs(gates["budget"], rules.within(e["monthly_cost"], prefs["budget"]["hard_max"]))
                trip = trips.get((home["building"]["id"], "clinic"))
                self.assertIs(gates["commute:clinic"], rules.best_option(trip, clinic, prefs["move_in"]["latest"])[0])


class Refusals(unittest.TestCase):
    """Each case breaks one valid example in one way and expects one complaint about that place."""

    def refuses(self, name, path, value, says, i=0):
        doc = example(name, i)
        self.assertEqual(contracts.check(name if name in contracts.names() else contracts.BUNDLE[name][0], doc), [])
        put(doc, path, value)
        problems = contracts.check(contracts.BUNDLE[name][0], doc)
        self.assertTrue(any(says in p for p in problems), f"wanted {says!r}, got {problems}")

    def test_shapes(self):
        self.refuses("listings", ["rent", "gross"], "3200", "rent.gross: must be number or null")
        self.refuses("listings", ["floor"], True, "floor: must be integer or null")
        self.refuses("listings", ["surprise"], 1, "unknown field 'surprise'")
        self.refuses("listings", ["last_checked_at"], "2030-01-10T09:00:00", "not a valid date-time")
        self.refuses("preferences", ["move_in", "latest"], "2030-02-30", "not a valid date")
        self.refuses("listings", ["links", 0, "url"], "http://plain.example.com", "does not match")

    def test_every_fact_needs_a_source_that_said_it(self):
        self.refuses("listings", ["features", "pets"], "allowed", "features.pets: has a value but no source")
        self.refuses("listings", ["rent", "gross"], 3100, "rent.gross: does not match")
        self.refuses("listings", ["rent", "gross"], None, "points at a field that is null")
        self.refuses("listings", ["field_sources", "rent.gross"], "nobody", "unknown observation")
        self.refuses("listings", ["observations", 0, "source_id"], None, "source_id is null exactly when")

    def test_only_cleared_documented_sources_run_by_themselves(self):
        self.refuses("sources", ["access", "permission"], "unclear", "needs permission 'permitted'")
        self.refuses("sources", ["access", "terms_url"], None, "access.terms_url: is required")
        self.refuses("sources", ["access", "automated"], True, "may be read automatically", i=2)
        self.refuses("sources", ["limits", "min_interval_minutes"], None, "is required for automated reading")

    def test_a_partner_feed_rests_on_recorded_permission(self):
        doc = example("sources")
        doc["access"].update(method="partner_feed", docs_url=None, terms_url=None, basis="Permission by email from the manager.")
        self.assertEqual(contracts.check("source", doc), [])
        doc["access"]["reviewed_on"] = None
        self.assertEqual(len(contracts.check("source", doc)), 1)

    def test_a_wrong_match_proves_nothing(self):
        self.refuses("building-checks", ["finding"], "no_record", "belongs to another building", i=1)

    def test_commutes(self):
        self.refuses("commutes", ["options", 0, "door_to_door", "worst"], 20, "is after or above")
        self.refuses("commutes", ["options", 0, "door_to_door", "worst"], None, "'unknown' exactly when")
        self.refuses("commutes", ["options", 1, "legs", 1, "minutes"], {"best": 16, "typical": 40, "worst": 40}, "shorter than its legs")

    def test_shortlist(self):
        self.refuses("shortlist", ["entries", 0, "gates", 1, "result"], None, "should be 'check'")
        self.refuses("shortlist", ["entries", 0, "score"], 99, "does not add up")
        self.refuses("shortlist", ["entries", 0, "rank"], 2, "no gap or tie")

    def test_rank_order_puts_confirmed_fits_first(self):
        doc = example("shortlist")
        doc["entries"][0]["rank"], doc["entries"][-1]["rank"] = doc["entries"][-1]["rank"], doc["entries"][0]["rank"]
        self.assertTrue(any("rank order" in p for p in contracts.check("shortlist", doc)))

    def test_nothing_can_claim_the_system_sent_a_message(self):
        self.refuses("drafts", ["status"], "sent", "must be one of")
        self.refuses("drafts", ["marked_sent_at"], None, "is set exactly when")

    def test_preferences(self):
        self.refuses("preferences", ["wants", 0, "accept"], ["in_unit"], "is not a value of outdoor")
        self.refuses("preferences", ["destinations", 0, "max_worst_case_minutes"], 20, "is after or above")
        self.refuses("preferences", ["destinations", 0, "person_id"], "nobody", "unknown person")
        self.refuses("interview", ["sections", 0, "questions", 0, "writes"], "budget.salary", "is not a preferences field")

    def test_map(self):
        self.refuses("map-scene", ["surroundings", "scale_note"], None, "is given exactly when")
        self.refuses("map-scene", ["buildings", 1, "emphasis"], "focus", "only one building")
        self.refuses("map-scene", ["buildings", 0, "footprint", "coordinates", 0, 0], [0, 0], "must end where it starts")

    def test_city_paths_stay_inside_the_pack(self):
        for path in ("../secrets.json", "/etc/hosts", "a/../../b", "C:\\x"):
            with self.subTest(path):
                self.refuses("city", ["datasets", 0, "path"], path, "does not match")

    def test_setup_report_cannot_overstate(self):
        self.refuses("setup-report", ["ready", "full"], True, "does not agree with the checks")


class Links(unittest.TestCase):
    def problems(self, change):
        docs = copy.deepcopy(HARBOR)
        change(docs)
        return contracts._links(docs)

    def expect(self, says, change):
        found = self.problems(change)
        self.assertTrue(any(says in p for p in found), f"wanted {says!r}, got {found}")

    def test_drafts_become_history(self):
        def news(d):
            put(d, ["listings", 0, "field_sources", "rent.gross"], "gull-12c-0107")
        self.assertEqual([p for p in self.problems(news) if p.startswith("draft")], [])

        def off(d):
            put(d, ["preferences", "contact", "drafts_enabled"], False)
            put(d, ["preferences", "updated_at"], "2030-02-01T09:00:00-02:00")
        self.assertEqual([p for p in self.problems(off) if "draft" in p], [])

    def test_a_run_of_reads_begins_before_it_ends(self):
        listing = copy.deepcopy(HARBOR["listings"][0])
        o = listing["observations"][0]
        o["earlier_reads"] = ["2029-12-01T09:00:00-02:00", "2029-12-02T09:00:00-02:00"]
        self.assertEqual(contracts.check("listing", listing), [])
        for wrong in (o["earlier_reads"][::-1], ["2031-12-01T09:00:00-02:00"], [o["observed_at"]]):
            o["earlier_reads"] = wrong
            self.assertTrue(any("earlier_reads" in p for p in contracts.check("listing", listing)), wrong)

    def test_a_firm_lease_or_size_needs_a_number(self):
        prefs = copy.deepcopy(HARBOR["preferences"])
        self.assertEqual(rules.firm(prefs), set())
        for lease, least, strength, says in (({"min": None, "max": None, "strength": "must"}, 500, "prefer", "lease_months"), ({"min": 12, "max": None}, None, "must", "min_area"),
                                             ({"min": 12, "max": None}, 0, "must", "min_area")):
            prefs.update(lease_months=lease, min_area=least, min_area_strength=strength)
            self.assertTrue(any(p.startswith(says) for p in contracts.check("preferences", prefs)), says)
        prefs.update(lease_months={"min": None, "max": 6, "strength": "must"}, min_area=40, min_area_strength="must")
        self.assertEqual((contracts.check("preferences", prefs), rules.firm(prefs)), ([], {"lease", "size"}))
        prefs.update(lease_months={"min": None, "max": 6, "strength": "prefer"}, min_area_strength="prefer")
        self.assertEqual((contracts.check("preferences", prefs), rules.firm(prefs)), ([], set()))

    def test_a_limit_is_a_gate_or_a_mark(self):
        shortlist = copy.deepcopy(HARBOR["shortlist"])
        shortlist["entries"][0]["over_limits"] = [{"key": "budget", "note": "Over"}]
        self.assertTrue(any("not both" in p for p in contracts.check("shortlist", shortlist)))
        self.assertFalse(rules.rules_out({"hard_max": 1}))
        self.assertTrue(rules.rules_out({"over_limit": "rule_out"}))

    def test_links(self):
        self.expect("unknown source", lambda d: d["sources"].pop(0))
        self.expect("had not turned them on", lambda d: put(d, ["preferences", "contact", "drafts_enabled"], False))
        self.expect("not marked as sent", lambda d: put(d, ["drafts", 0, "status"], "draft"))
        self.expect("currency differs", lambda d: put(d, ["listings", 0, "rent", "currency"], "EUR"))
        self.expect("unknown listing", lambda d: d["listings"].pop(0))
        self.expect("a travel mode the city does not have", lambda d: put(d, ["city", "travel_modes"], ["walk"]))
        self.expect("does not state rent.gross", lambda d: put(d, ["drafts", 0, "facts_used", 0, "observation_id"], "nobody"))
        self.expect("is not cleared for reading", lambda d: put(d, ["sources", 1, "access", "permission"], "unclear"))

    def test_strict_json(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "city.json"
            for text in ('{"a": NaN}', '{"a": 1, "a": 2}', "{"):
                path.write_text(text)
                self.assertEqual(len(contracts.check_bundle(folder)), 1)


class Rules(unittest.TestCase):
    day = "2030-02-15"

    def setUp(self):
        self.goal = copy.deepcopy(HARBOR["preferences"]["destinations"][0])
        self.trip = copy.deepcopy(HARBOR["commutes"][0])
        self.mixed, self.subway, self.walk = self.trip["options"]

    def ok(self, option, day="2030-01-15"):
        return rules.option_ok(option, self.goal, day)

    def test_mixed_routes(self):
        self.assertIs(self.ok(self.mixed), True)
        self.goal["allow_mixed"] = False
        self.assertIs(self.ok(self.mixed), False)
        self.assertIs(self.ok(self.subway), True)

    def test_walking_to_the_train_is_not_a_walking_commute(self):
        self.assertNotIn("walk", self.goal["allowed_modes"])
        self.assertIs(self.ok(self.subway), True)
        self.assertIs(self.ok(self.walk), False)

    def test_slowest_time(self):
        self.goal["max_worst_case_minutes"] = 44
        self.assertIs(self.ok(self.subway), False)
        self.subway["door_to_door"]["worst"] = None
        self.assertIsNone(self.ok(self.subway))
        self.goal["max_worst_case_minutes"] = None
        self.assertIs(self.ok(self.subway), True)

    def test_a_closure_without_an_end_date_stays_closed(self):
        self.assertIs(self.ok(self.mixed, "2030-01-19"), True)
        self.assertIs(self.ok(self.mixed, "2031-01-01"), False)
        self.mixed["disruptions"][0]["until"] = "2030-02-01"
        self.assertIs(self.ok(self.mixed, "2030-01-31"), False)
        self.assertIs(self.ok(self.mixed, "2030-02-01"), True)
        self.assertEqual(rules.best_option(HARBOR["commutes"][0], self.goal, self.day)[1]["id"], "subway")

    def test_not_measured_is_not_a_refusal(self):
        self.assertEqual(rules.best_option(None, self.goal, self.day), (None, None))
        self.assertEqual(rules.best_option({**self.trip, "options": []}, self.goal, self.day), (None, None))

    def test_monthly_cost(self):
        home, budget = example("listings"), dict(HARBOR["preferences"]["budget"])
        self.assertEqual(rules.monthly_cost(home, budget), 3010)
        self.assertEqual(rules.monthly_cost(home, {**budget, "basis": "gross", "include_required_fees": False}), 3200)
        home["rent"]["gross"] = None
        self.assertIsNone(rules.monthly_cost(home, {**budget, "basis": "gross"}))

    def test_emphasis(self):
        entry = {"interest": "none", "verdict": "check"}
        self.assertEqual(rules.emphasis([entry]), "candidate")
        self.assertEqual(rules.emphasis([entry, {"interest": "visiting", "verdict": "miss"}]), "interested")
        self.assertEqual(rules.emphasis([{"interest": "passed", "verdict": "fit"}]), "muted")
        self.assertEqual(rules.emphasis([{"interest": "passed", "verdict": "fit"}], selected=True), "focus")


class Workspace(unittest.TestCase):
    def test_it_ignores_itself_and_wins_over_shipped_cities(self):
        with tempfile.TemporaryDirectory() as folder:
            root = workspace.open_workspace(Path(folder) / "mine")
            self.assertEqual((root / ".gitignore").read_text(), "*\n")
            (root / "cities" / "somewhere").mkdir()
            (root / "cities" / "somewhere" / "city.json").write_text(json.dumps(HARBOR["city"]))
            self.assertEqual(workspace.city_folder("somewhere", root), root / "cities" / "somewhere")
            with self.assertRaises(FileNotFoundError):
                workspace.city_folder("nowhere", root)


if __name__ == "__main__":
    unittest.main()
