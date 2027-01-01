"""Invented responses only. The transport has no network implementation."""
import json
import unittest
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError
from urllib.parse import quote

from aptsearch import contracts
from aptsearch.ports import Blocked, FetchContext, NeedsSetup, SourceError
from adapters import HpdBuildings, PartnerFeed, Registry, hpd_source

NOW = datetime(2027, 1, 1, 23, 57, tzinfo=timezone.utc)
ENDPOINT = "https://partner.example.org/open-units.json"
KEY = "invented/token+example"
UNIT = {"key": "row-7", "building_id": "example-house", "claims": {"unit": "7A", "size.bedrooms": 2}}


def source():
    return {
        "schema_version": "1.0", "id": "example-feed", "name": "Example feed",
        "city_ids": ["example-city"], "kind": "official_building", "homepage": "https://partner.example.org",
        "access": {"method": "partner_feed", "permission": "permitted", "automated": True,
                   "basis": "Invented agreement for offline tests only.", "docs_url": None,
                   "terms_url": None, "reviewed_on": "2026-12-31"},
        "requires_env": ["EXAMPLE_KEY"],
        "limits": {"min_interval_minutes": 5, "max_requests_per_day": 8,
                   "retention": "Do not store raw responses."},
        "coverage": {"complete": True, "building_ids": ["example-house"], "note": None},
        "attribution": "Example provider.",
    }


def snapshot(*rows, complete=True):
    return json.dumps({"complete": complete, "units": list(rows)}).encode()


class Offline:
    def __init__(self, *replies):
        self.replies = iter(replies)
        self.calls = []

    def get(self, url, headers=None, timeout=20):
        self.calls.append((url, headers))
        reply = next(self.replies)
        if isinstance(reply, Exception):
            raise reply
        return reply


class PartnerTests(unittest.TestCase):
    def setUp(self):
        self.doc = source()
        self.http = Offline(snapshot(UNIT))

    def adapter(self):
        return PartnerFeed(self.doc, endpoint=ENDPOINT)

    def context(self, minutes=0, env=None):
        return FetchContext(NOW + timedelta(minutes=minutes), {"id": "example-city"},
                            {"EXAMPLE_KEY": KEY} if env is None else env, self.http)

    def test_valid_read(self):
        doc = contracts.require("source", self.doc)
        row = dict(UNIT, status="active", url="https://partner.example.org/units/7?sid=abc#fragment")
        self.http = Offline(snapshot(row))
        result = self.adapter().fetch(self.context())
        self.assertTrue(result.complete)
        self.assertEqual(result.skipped, [])
        record = contracts.require("source-record", result.records[0])
        self.assertEqual(record["status_hint"], "active")
        observation = record["observation"]
        self.assertEqual(observation["url"], "https://partner.example.org/units/7")
        self.assertEqual(observation["source_key"], row["key"])
        self.assertEqual(observation["source_id"], doc["id"])
        self.assertEqual(observation["observed_at"], NOW.isoformat())
        self.assertEqual(observation["claims"], UNIT["claims"])
        for text in (observation["note"], result.note):
            self.assertIn(doc["attribution"], text)
            self.assertIn(doc["limits"]["retention"], text)
        self.assertNotIn(KEY, repr(result))

    def test_invalid_or_unapproved_source(self):
        for access in ({"automated": False}, {"permission": "unclear"}, {"method": "link_only"},
                       {"reviewed_on": None}, {"method": "documented_api"}, {"basis": ""}):
            with self.subTest(access=access), self.assertRaises(NeedsSetup):
                self.doc = source()
                self.doc["access"].update(access)
                self.adapter()
        for doc in (None, {}, dict(source(), requires_env=["invalid"]), dict(source(), unknown=KEY)):
            with self.assertRaises(NeedsSetup) as error:
                PartnerFeed(doc, endpoint=ENDPOINT)
            self.assertNotIn(KEY, str(error.exception))
        self.assertFalse(self.http.calls)

    def test_wrong_feed_type_and_scope(self):
        self.doc["access"].update(method="public_feed", docs_url=ENDPOINT, terms_url=ENDPOINT)
        contracts.require("source", self.doc)
        with self.assertRaises(NeedsSetup):
            self.adapter()
        self.doc = source()
        self.doc["coverage"].update(complete=False, building_ids=[])
        with self.assertRaises(NeedsSetup):
            self.adapter()

    def test_unsupported_retention_refused_before_request(self):
        self.doc["limits"]["retention"] = "Purge all derived data after one day."
        with self.assertRaises(NeedsSetup):
            self.adapter()
        self.assertFalse(self.http.calls)

    def test_configuration_is_a_snapshot(self):
        adapter = self.adapter()
        self.doc["access"]["automated"] = False
        adapter.source["requires_env"].append("OTHER_KEY")
        self.assertEqual(adapter.source, source())
        self.assertTrue(adapter.fetch(self.context()).complete)

    def test_unsafe_endpoint(self):
        for url in ("http://partner.example.org/feed", "https://other.example.org/feed",
                    "https://x:y@partner.example.org/feed", ENDPOINT + "?key=abc", ENDPOINT + "#token"):
            with self.subTest(url=url), self.assertRaises(NeedsSetup):
                PartnerFeed(self.doc, endpoint=url)

    def test_missing_setup(self):
        for ctx in (self.context(env={}), self.context(env={"EXAMPLE_KEY": " "}),
                    self.context(env={"EXAMPLE_KEY": "one\ntwo"}),
                    FetchContext(NOW, {"id": "example-city"}, {"EXAMPLE_KEY": KEY}),
                    FetchContext(NOW, {"id": "wrong"}, {}, self.http),
                    FetchContext(NOW.replace(tzinfo=None), {"id": "example-city"}, {}, self.http)):
            with self.assertRaises(NeedsSetup):
                self.adapter().fetch(ctx)
        self.assertFalse(self.http.calls)

    def test_only_declared_credentials_are_read_and_sent_in_header(self):
        class Env:
            def get(self, name):
                if name != "EXAMPLE_KEY":
                    raise AssertionError("Unexpected environment lookup")
                return KEY
        self.adapter().fetch(self.context(env=Env()))
        self.assertEqual(self.http.calls, [(ENDPOINT, {"Authorization": "Bearer " + KEY})])

    def test_fail_closed_on_secret_echo(self):
        for echo in (KEY, quote(KEY, safe=""), quote(quote(KEY, safe=""), safe="")):
            for row in (dict(UNIT, url="https://partner.example.org/" + echo),
                        dict(UNIT, claims={"unit": "7A", "size.area_note": echo})):
                self.http = Offline(snapshot(row))
                with self.assertRaises(SourceError) as error:
                    self.adapter().fetch(self.context())
                self.assertNotIn(echo, str(error.exception))
                self.assertIsNone(error.exception.__context__)

    def test_no_keys_in_source_notes_or_urls(self):
        for field in ("attribution", "homepage"):
            self.doc = source()
            self.doc[field] = "https://partner.example.org/" + KEY
            with self.assertRaises(NeedsSetup) as error:
                self.adapter().fetch(self.context())
            self.assertNotIn(KEY, str(error.exception))
        self.assertFalse(self.http.calls)

    def test_http_refusals_increase_backoff_without_retries(self):
        for code in (401, 403, 429):
            with self.subTest(code=code):
                refusal = HTTPError(ENDPOINT, code, KEY, {}, None)
                self.http = Offline(refusal, refusal, snapshot(UNIT), refusal)
                adapter = self.adapter()
                for minute, wait, calls in ((0, 10, 1), (9, 10, 1), (10, 30, 2), (29, 30, 2)):
                    with self.assertRaises(Blocked) as error:
                        adapter.fetch(self.context(minute))
                    self.assertEqual(adapter.retry_at, NOW + timedelta(minutes=wait))
                    self.assertEqual(len(self.http.calls), calls)
                    self.assertNotIn(KEY, str(error.exception))
                    self.assertIsNone(error.exception.__context__)
                self.assertTrue(adapter.fetch(self.context(30)).complete)
                with self.assertRaises(Blocked):
                    adapter.fetch(self.context(35))
                self.assertEqual(adapter.retry_at, NOW + timedelta(minutes=45))

    def test_ports_blocked_and_other_failures_are_sanitized(self):
        for failure in (Blocked(KEY), SourceError(KEY), HTTPError(ENDPOINT, 500, KEY, {}, None), OSError(KEY)):
            self.http = Offline(failure)
            adapter = self.adapter()
            with self.assertRaises(SourceError) as error:
                adapter.fetch(self.context())
            self.assertEqual(isinstance(error.exception, Blocked), isinstance(failure, Blocked))
            self.assertNotIn(KEY, str(error.exception))
            self.assertIsNone(error.exception.__context__)
            with self.assertRaises(Blocked):
                adapter.fetch(self.context(1))
            self.assertEqual(len(self.http.calls), 1)

    def test_interval_and_rolling_daily_cap_include_failures(self):
        self.doc["limits"]["max_requests_per_day"] = 2
        self.http = Offline(OSError(), snapshot(UNIT), snapshot(UNIT))
        adapter = self.adapter()
        with self.assertRaises(SourceError):
            adapter.fetch(self.context())
        with self.assertRaises(Blocked):
            adapter.fetch(self.context(4))
        adapter.fetch(self.context(5))
        with self.assertRaises(Blocked):
            adapter.fetch(self.context(1439))
        self.assertEqual(len(self.http.calls), 2)
        adapter.fetch(self.context(1440))
        self.assertEqual(len(self.http.calls), 3)

    def test_backoff_still_grows_under_a_one_request_daily_cap(self):
        self.doc["limits"]["max_requests_per_day"] = 1
        adapter = self.adapter()
        self.http = Offline(Blocked(), Blocked())
        with self.assertRaises(Blocked):
            adapter.fetch(self.context())
        self.assertEqual(adapter.retry_at, NOW + timedelta(days=1))
        with self.assertRaises(Blocked):
            adapter.fetch(self.context(1440))
        self.assertEqual(adapter.retry_at, NOW + timedelta(days=3))

    def test_keyless_partner_and_no_daily_cap(self):
        self.doc["requires_env"] = []
        self.doc["limits"].update(retention=None, max_requests_per_day=None)
        self.http = Offline(snapshot(UNIT), snapshot(UNIT))
        adapter = self.adapter()
        adapter.fetch(self.context())
        adapter.fetch(self.context(5))
        self.assertEqual(self.http.calls, [(ENDPOINT, {}), (ENDPOINT, {})])

    def test_malformed_json_and_invalid_envelope(self):
        for body in (b'{"units":[],"units":[],"complete":true}', b'{"units":[NaN],"complete":true}',
                     b"invalid", b'[]', b'{"units":[],"complete":1}', b'{"units":[],"complete":true,"next":2}'):
            self.http = Offline(body)
            with self.assertRaises(SourceError):
                self.adapter().fetch(self.context())

    def test_invalid_or_duplicate_rows_never_assert_completeness(self):
        for bad in (UNIT, {}, None, dict(UNIT, key="x", claims={"unit": 1}),
                    dict(UNIT, key="x", claims={"unit": "3", "size.area": -1}),
                    dict(UNIT, key="x", building_id="other"), dict(UNIT, key="x", status="unknown"),
                    dict(UNIT, key="x", url="https://user:pass@example.org/x")):
            self.http = Offline(snapshot(UNIT, bad))
            result = self.adapter().fetch(self.context())
            self.assertFalse(result.complete)
            self.assertEqual(len(result.records), 1)
            self.assertEqual(len(result.skipped), 1)
            self.assertIsNone(result.records[0]["status_hint"])

    def test_empty_incomplete_and_partial_coverage(self):
        for body in (snapshot(), snapshot(UNIT, complete=False)):
            self.http = Offline(body)
            self.assertFalse(self.adapter().fetch(self.context()).complete)
        self.doc["coverage"]["complete"] = False
        self.http = Offline(snapshot(UNIT))
        self.assertFalse(self.adapter().fetch(self.context()).complete)


class BuildingsTests(unittest.TestCase):
    def setUp(self):
        self.doc = hpd_source()
        self.dataset = {"id": "buildings", "as_of": "2026-12-01", "url": self.doc["homepage"]}
        self.city = {"id": self.doc["city_ids"][0], "datasets": [self.dataset]}
        self.targets = {"example-a": "9123456", "example-b": "9123457", "example-c": "9123458"}
        self.http = Offline(json.dumps([
            {"bin": "9123456", "buildingid": "1"}, {"bin": 9123456, "buildingid": 1},
            {"bin": "9123457", "buildingid": "2"}, {"bin": "9123457", "buildingid": "3"},
            {"bin": "9123459", "buildingid": "4"},
        ]).encode())
        self.context = FetchContext(NOW, self.city, {}, self.http)

    def test_citywide_projection_and_local_matches(self):
        adapter = HpdBuildings(self.doc)
        checks = adapter.check(self.context, self.targets)
        self.assertEqual([c["finding"] for c in checks], ["information", "unknown", "unknown"])
        for check in checks:
            contracts.require("building-check", check)
            self.assertEqual(check["as_of"], self.dataset["as_of"])
            self.assertIn(NOW.date().isoformat(), check["caveat"])
            self.assertIn(self.doc["attribution"], check["caveat"])
            self.assertIn(self.doc["limits"]["retention"], check["caveat"])
        self.assertEqual(self.http.calls, [(HpdBuildings.ENDPOINT, {})])
        for number in self.targets.values():
            self.assertNotIn(number, self.http.calls[0][0])
        with self.assertRaises(Blocked):
            adapter.check(self.context, self.targets)
        self.assertEqual(len(self.http.calls), 1)

    def test_public_source_is_pinned(self):
        for change in ({"homepage": "https://other.example.org"}, {"requires_env": ["OTHER_KEY"]},
                       {"kind": "portal"}, {"attribution": None}):
            with self.assertRaises(NeedsSetup):
                HpdBuildings(dict(self.doc, **change))

    def test_missing_dataset_or_invalid_bin_never_requests(self):
        adapter = HpdBuildings(self.doc)
        with self.assertRaises(NeedsSetup):
            adapter.check(self.context, {"example-a": "unknown"})
        self.city["datasets"] = []
        with self.assertRaises(NeedsSetup):
            adapter.check(self.context, self.targets)
        self.assertFalse(self.http.calls)

    def test_unexpected_columns_or_invalid_rows_rejected(self):
        for body in (b'{}', b'[{"extra":"field"}]', b'[{"bin":"9123456"}]'):
            ctx = FetchContext(NOW, self.city, {}, Offline(body))
            with self.assertRaises(SourceError):
                HpdBuildings(self.doc).check(ctx, self.targets)

    def test_registry_preserves_the_request_budget(self):
        registry = Registry()
        adapter = HpdBuildings(self.doc)
        registry.register(adapter)
        registry.register(PartnerFeed(source(), endpoint=ENDPOINT))
        self.assertIs(registry.lookup(self.doc["id"]), adapter)
        self.assertEqual(registry.by_kind("public_dataset"), (adapter,))
        self.assertEqual(registry.by_kind("portal"), ())
        with self.assertRaises(ValueError):
            registry.register(HpdBuildings(self.doc))
        with self.assertRaises(KeyError):
            registry.lookup("missing")
