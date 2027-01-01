"""python3 -m unittest discover -s starter/tests

Runs the real server on a free local port against a copy of the sample. No network, no browser.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection
from pathlib import Path
from unittest import mock

STARTER = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(STARTER.parent), str(STARTER)]
sys.dont_write_bytecode = True

from aptsearch import contracts  # noqa: E402
from starter_app import checks  # noqa: E402
from starter_app.bridge import Bridge  # noqa: E402
from starter_app.search import Refused, Search, copy_sample, new_search  # noqa: E402
from starter_app.server import Server  # noqa: E402

SCRATCH = STARTER / ".tmp"


class Folder(unittest.TestCase):
    def setUp(self):
        SCRATCH.mkdir(exist_ok=True)
        self.root = Path(tempfile.mkdtemp(dir=SCRATCH))
        self.addCleanup(shutil.rmtree, self.root)
        self.folder = self.root / "sample-search"
        copy_sample(self.folder)
        self.bridge = Bridge()
        self.search = Search(self.folder, self.bridge)

    def turn_on_drafts(self, **contact):
        prefs = self.search.docs["preferences"]
        self.search.set_preferences({**prefs, "contact": {**prefs["contact"], "drafts_enabled": True, **contact}})


class SampleTests(Folder):
    def test_sample_is_current_and_valid(self):
        self.assertEqual(subprocess.run([sys.executable, "-B", STARTER / "sample" / "build.py", "--check"], capture_output=True).returncode, 0)
        self.assertEqual(contracts.check_bundle(STARTER / "sample"), [])

    def test_sample_cannot_be_mistaken_for_real(self):
        self.assertTrue(self.search.docs["city"]["synthetic"])
        everything = "".join(p.read_text() for p in (STARTER / "sample").glob("*.json"))
        self.assertEqual({u.split("/")[2] for u in re.findall(r"https?://[^\s\"]+", everything)}, {"example.com"})
        self.assertEqual(set(re.findall(r"[\w.]+@([\w.]+)", everything)), {"example.com"})
        self.assertEqual({p for p in re.findall(r"\b\d{3}-\d{4}\b", everything) if not p.startswith("555-01")}, set())

    def test_every_verdict_is_on_show(self):
        entries = self.search.state()["shortlist"]["entries"]
        self.assertEqual({e["verdict"] for e in entries}, {"fit", "check", "miss"})
        self.assertEqual(len(entries), len(self.search.docs["listings"]))

    def test_unmeasured_and_uncertain_trips_stay_open(self):
        trips = self.search.trips()
        self.assertIsNone(trips["bedford-annex"]["les-studio"]["answer"])
        self.assertIsNone(trips["refinery-row"]["les-studio"]["judged"]["ferry"])      # delays announced, slowest time unknown
        self.assertIs(trips["southside-mews"]["design-lab"]["answer"], False)               # fine on a normal day, too slow on a bad one


class SearchTests(Folder):
    def test_marks_survive_a_restart(self):
        self.search.decide("riverbend-tower:5a", {"interest": "favorite"})
        self.search.decide("riverbend-tower:5a", {"note": "  Ask about noise. "})
        again = Search(self.folder, self.bridge)
        self.assertEqual(again.decisions["riverbend-tower:5a"], {"interest": "favorite", "note": "Ask about noise."})
        self.assertEqual(next(e for e in again.shortlist()["entries"] if e["listing_id"] == "riverbend-tower:5a")["interest"], "favorite")

    def test_bad_marks_are_refused(self):
        for id_, change in (("nowhere", {"interest": "favorite"}), ("riverbend-tower:5a", {"interest": "love"}), ("riverbend-tower:5a", {"rent": 1}), ("riverbend-tower:5a", {"note": 4})):
            with self.assertRaises(Refused):
                self.search.decide(id_, change)

    def test_commute_limit_changes_the_verdict(self):
        verdict = lambda: next(e for e in self.search.shortlist()["entries"] if e["listing_id"] == "riverbend-tower:12c")["verdict"]
        self.assertEqual(verdict(), "fit")
        prefs = json.loads(json.dumps(self.search.docs["preferences"]))
        prefs["destinations"][1].update(max_typical_minutes=10, max_worst_case_minutes=12)
        self.search.set_preferences(prefs)
        self.assertNotEqual(verdict(), "fit")

    def test_invalid_preferences_change_nothing(self):
        prefs = self.search.docs["preferences"]
        for bad in ({**prefs, "budget": {**prefs["budget"], "comfort_max": 9999}}, {**prefs, "id": "other"}, {**prefs, "areas": {**prefs["areas"], "prefer": ["atlantis"]}},
                    {**prefs, "destinations": [{**prefs["destinations"][0], "allowed_modes": ["tram"]}]}, {}):
            with self.assertRaises(Refused):
                self.search.set_preferences(bad)
        self.assertEqual(self.search.docs["preferences"], prefs)

    def test_drafts_stay_off_until_turned_on(self):
        with self.assertRaises(Refused) as caught:
            self.search.add_draft("riverbend-tower:12c", "inquiry")
        self.assertEqual(caught.exception.code, 403)
        self.assertEqual(self.search.docs["drafts"], [])

    def test_draft_life(self):
        self.turn_on_drafts(signature="Robin")
        draft = self.search.add_draft("berry-court:3f", "inquiry")
        self.assertIn("features.pets", draft["asks"])
        id_ = draft["id"]
        self.search.edit_draft(id_, {"body": draft["body"] + "\n"})
        with self.assertRaises(Refused):
            self.search.add_draft("berry-court:3f", "follow_up", id_)
        self.search.edit_draft(id_, {"status": "sent_by_user"})
        sent = self.search.docs["drafts"][0]
        self.assertTrue(sent["marked_sent_at"] and sent["follow_up_on"])
        with self.assertRaises(Refused):
            self.search.edit_draft(id_, {"body": "changed"})
        with self.assertRaises(Refused):
            self.search.edit_draft(id_, {"to": None})
        self.assertEqual(self.search.add_draft("berry-court:3f", "follow_up", id_)["follows"], id_)
        self.assertEqual(contracts.check_bundle(self.folder), [])

    def test_a_draft_never_stops_the_search_from_opening(self):
        """News about the home, or turning drafts off, makes an old draft history. It is not damage."""
        self.turn_on_drafts()
        id_ = self.search.add_draft("northside-house:8d", "inquiry")["id"]
        home = self.search.listing("northside-house:8d")
        self.search.add_homes({"home": {"address": home["building"]["address"], "unit": home["unit"], "rent": home["rent"]["gross"] + 50}})
        self.assertEqual(contracts.check_bundle(self.folder), [])
        with self.assertRaises(Refused):
            Search(self.folder, self.bridge).edit_draft(id_, {"status": "ready"})        # but it cannot be passed off as current
        prefs = self.search.docs["preferences"]
        self.search.set_preferences({**prefs, "contact": {**prefs["contact"], "drafts_enabled": False}})
        self.assertEqual(contracts.check_bundle(self.folder), [])
        self.assertEqual(len(Search(self.folder, self.bridge).docs["drafts"]), 1)

    def test_private_answers_stay_out_of_drafts(self):
        self.turn_on_drafts()
        self.search.decide("berry-court:3f", {"note": "Secret note"})
        text = json.dumps(self.search.add_draft("berry-court:3f", "tour_request"))
        for private in ("Secret note", "Robin", "Design Lab", "3,700", "3700"):
            self.assertNotIn(private, text)

    def test_adding_a_home_keeps_unknowns_unknown(self):
        result = self.search.add_homes({"home": {"building.address": "7 Test Lane", "unit": "9Z", "rent.gross": "3000"}})
        home = self.search.listing(result["added"][0])
        self.assertEqual((home["rent"]["gross"], home["features"]["pets"], home["building"]["location"]), (3000, None, None))
        self.assertEqual(contracts.check_bundle(self.folder), [])

    def test_reading_an_export(self):
        rows = "address,unit,rent,beds\n8 Test Lane,1A,2900,1\n8 Test Lane,1B,2950,2\n"
        result = self.search.add_homes({"name": "../../homes.csv", "text": rows, "exported_at": "2027-01-04"})
        self.assertEqual((result["read"], len(result["added"])), (2, 2))
        self.assertTrue(all(p.parent == self.folder / "imports" for p in self.root.rglob("*.csv")))
        self.assertIn("homes.csv", self.search.add_homes({"name": "../../homes.csv", "text": "address,Colour\n8 Test Lane,red\n", "exported_at": "2027-01-04", "preview": True})["skipped"][0])
        for bad in ({"name": "homes.exe", "text": rows, "exported_at": "2027-01-04"}, {"name": "homes.csv", "text": rows, "exported_at": ""}, {"name": "homes.csv"}):
            with self.assertRaises(Refused):
                self.search.add_homes(bad)

    def test_a_preview_saves_nothing_and_columns_can_be_named(self):
        rows = "address,unit,Asking,Colour\n8 Test Lane,1A,2900,red\nRiverbend Tower,,x,\n"
        ask = {"name": "homes.csv", "text": rows, "exported_at": "2027-01-04", "preview": True}
        before = {p: p.read_bytes() for p in self.folder.rglob("*") if p.is_file()}
        first = self.search.add_homes(ask)
        self.assertEqual({c["heading"]: c["field"] for c in first["columns"]}, {"address": "building.address", "unit": "unit", "Asking": None, "Colour": None})
        second = self.search.add_homes({**ask, "mapping": {"Asking": "rent.gross", "Colour": None}})
        self.assertEqual((second["read"], second["new"], second["known"]), (2, 2, 0))
        self.assertLess({"rent.gross", "unit"}, set(second["fields"]))
        self.assertEqual({p: p.read_bytes() for p in self.folder.rglob("*") if p.is_file()}, before)
        added = self.search.add_homes({**ask, "preview": False, "mapping": {"Asking": "rent.gross", "Colour": None}})["added"]
        self.assertEqual(self.search.listing(added[0])["rent"]["gross"], 2900)
        self.assertEqual(self.search.add_homes({**ask, "mapping": {"Asking": "rent.gross"}})["new"], 0)
        with self.assertRaises(Refused):
            self.search.add_homes({**ask, "mapping": {"Asking": "nonsense"}})

    def test_every_fact_names_its_source_and_age(self):
        state = self.search.state()
        for l in state["listings"]:
            self.assertEqual(set(state["facts"][l["id"]]), set(l["field_sources"]))
            self.assertEqual(set(state["freshness"][l["id"]]), {"last_seen_at", "days", "stale", "text"})
        self.assertTrue(all(f["source"] and f["observed_at"] for facts in state["facts"].values() for f in facts.values()))

    def test_a_looked_up_trip_settles_the_question_and_can_be_taken_back(self):
        goal = self.search.docs["preferences"]["destinations"][0]
        gate = lambda: next(g["result"] for e in self.search.shortlist()["entries"] if e["listing_id"] == "bedford-annex:3c" for g in e["gates"] if g["key"] == f"commute:{goal['id']}")
        self.assertIsNone(gate())
        way = {"building_id": "bedford-annex", "destination_id": goal["id"], "looked_up_on": "2027-01-04", "legs": [{"mode": goal["allowed_modes"][0], "minutes": 5}], "worst_minutes": 6, "worst_basis": "observed_range"}
        [made] = self.search.add_trips({"trip": way})["added"]
        self.assertTrue(gate())
        self.assertEqual(self.search.state()["trips"]["bedford-annex"][goal["id"]]["mine"][made["option_id"]]["days"], 1)
        self.assertEqual(contracts.check_bundle(self.folder), [])
        self.assertTrue(Search(self.folder, self.bridge).saved_trips)
        self.search.remove_trip(made)
        self.assertIsNone(gate())
        with self.assertRaises(Refused):
            self.search.remove_trip(made)
        with self.assertRaises(Refused):
            self.search.add_trips({"trip": {**way, "worst_minutes": 2}})

    def test_a_place_that_moves_takes_its_trips_along(self):
        """Trips to the old address answer nothing about the new one, and must not stop the search from opening."""
        prefs, before = self.search.docs["preferences"], self.search.docs["commutes"]
        moved = json.loads(json.dumps(prefs))
        id_ = moved["destinations"][0]["id"]
        moved["destinations"][0]["location"]["lat"] += .001
        gone = {**prefs, "destinations": prefs["destinations"][1:]}
        for changed in (moved, gone):
            self.search.set_preferences(changed)
            self.assertNotIn(id_, {c["destination_id"] for c in self.search.docs["commutes"]})
            self.assertEqual(contracts.check_bundle(self.folder), [])
            Search(self.folder, self.bridge).set_preferences(prefs)
            self.search = Search(self.folder, self.bridge)
            self.assertCountEqual([(c["building_id"], c["destination_id"]) for c in self.search.docs["commutes"]], [(c["building_id"], c["destination_id"]) for c in before])

    def test_a_failed_save_changes_nothing(self):
        self.turn_on_drafts()
        prefs, id_ = self.search.docs["preferences"], "riverbend-tower:5a"
        answer = {"listing_id": id_, "field": "size.area", "value": 600, "basis": "seen", "learned_on": "2027-01-04"}
        trip = {"building_id": "bedford-annex", "destination_id": prefs["destinations"][0]["id"], "legs": [{"mode": "walk", "minutes": 5}]}
        self.search.settle(answer)
        files = lambda: {p.name: p.read_bytes() for p in self.folder.rglob("*") if p.is_file()}
        before, state = files(), self.search.state()
        for act in (lambda: self.search.settle({**answer, "value": 700}), lambda: self.search.unsettle({"listing_id": id_, "field": "size.area"}), lambda: self.search.decide(id_, {"interest": "passed"}),
                    lambda: self.search.add_homes({"home": {"address": "7 Test Lane"}}), lambda: self.search.add_trips({"trip": trip}), lambda: self.search.add_draft(id_, "inquiry"),
                    lambda: self.search.set_preferences({**prefs, "min_area": 1})):
            with mock.patch("starter_app.search.os.replace", side_effect=OSError("disk full")), self.assertRaises(OSError):
                act()
            self.assertEqual((files(), self.search.state()), (before, state))

    def test_your_own_answer_survives_a_restart_and_can_be_taken_back(self):
        prefs = self.search.docs["preferences"]
        self.search.set_preferences({**prefs, "min_area": 600, "min_area_strength": "must"})
        home = self.search.add_homes({"home": {"address": "7 Test Lane", "unit": "1", "size": "about 600"}})["added"][0]
        sizes = lambda s: next(g for e in s.shortlist()["entries"] if e["listing_id"] == home for g in e["gates"] if g["key"] == "size")
        listings, plain = (self.folder / "listings.json").read_bytes(), sizes(self.search)
        answer = {"listing_id": home, "field": "size.area", "value": "640", "basis": "asked", "learned_on": "2027-01-05"}
        for bad in ({"value": "about 640"}, {"basis": "guess"}, {"learned_on": "2027-01-06"}, {"field": "rent.gross"}, {"listing_id": "nowhere"}, {"value": True}, {"value": None}, {"extra": 1}):
            with self.assertRaises(Refused, msg=bad):
                self.search.settle({**answer, **bad})
        self.assertFalse((self.folder / "resolutions.json").exists())
        self.search.settle(answer)
        again = Search(self.folder, self.bridge)
        for s in (self.search, again):
            self.assertEqual((sizes(s)["result"], sizes(s)["answered_by"]), (True, "you"))
        state = again.state()["disputes"][home]["size.area"]
        self.assertEqual((state["problem"], state["said"][0]["text"], state["answer"]["active"]), ("unclear", "“about 600”", True))
        self.assertEqual((again.summary()["settled_by_you"], (self.folder / "listings.json").read_bytes()), (1, listings))
        self.assertEqual(contracts.check_bundle(self.folder), [])
        again.unsettle({"listing_id": home, "field": "size.area"})
        self.assertEqual((sizes(Search(self.folder, self.bridge)), (self.folder / "listings.json").read_bytes()), (plain, listings))
        with self.assertRaises(Refused):
            again.unsettle({"listing_id": home, "field": "size.area"})
        again.settle(answer)
        again.reset()
        self.assertEqual(again.docs["resolutions"], [])

    def test_scene_follows_the_shortlist(self):
        self.search.decide("berry-court:3f", {"interest": "interested"})
        looks = {b["building_id"]: b["emphasis"] for b in self.search.scene("riverbend-tower")["buildings"]}
        self.assertEqual((looks["riverbend-tower"], looks["berry-court"], looks["northside-house"]), ("focus", "interested", "muted"))
        self.assertNotIn("bedford-annex", looks)

    def test_reset_is_only_for_the_sample(self):
        self.search.decide("riverbend-tower:5a", {"interest": "passed"})
        self.search.reset()
        self.assertEqual(self.search.decisions, {})
        self.search.sample = None
        with self.assertRaises(Refused):
            self.search.reset()

    def test_missing_core_is_said_not_faked(self):
        for part in ("shortlist", "draft", "scene", "import"):
            self.bridge.missing[part] = "Not here."
        state = self.search.state()
        self.assertIsNone(state["shortlist"])
        self.assertEqual(state["can"]["draft"], {"ok": False, "why": "Not here."})
        self.turn_on_drafts()
        with self.assertRaises(Refused):
            self.search.add_draft("riverbend-tower:12c", "inquiry")
        with self.assertRaises(Refused):
            self.search.scene()


class OwnSearchTests(Folder):
    def setUp(self):
        super().setUp()
        self.pack = self.root / "cities" / "harbor-city"
        self.pack.mkdir(parents=True)
        shutil.copyfile(STARTER.parent / "examples" / "harbor-city" / "city.json", self.pack / "city.json")

    def test_begin_and_open_again(self):
        folder = new_search(self.root, "spring-move", "harbor-city", "3,000", self.bridge)
        self.assertEqual(folder, self.root / "searches" / "spring-move")
        own = Search(folder, self.bridge)
        self.assertIsNone(own.sample)
        self.assertEqual((own.docs["preferences"]["budget"]["hard_max"], own.state()["shortlist"]["entries"]), (3000, []))
        own.add_homes({"home": {"building.address": "7 Test Lane", "rent.gross": "3500"}})
        entry = Search(folder, self.bridge).shortlist()["entries"][0]
        self.assertEqual(([x["key"] for x in entry["over_limits"]], entry["verdict"] == "miss"), (["budget"], False))
        prefs = own.docs["preferences"]
        own.set_preferences({**prefs, "budget": {**prefs["budget"], "over_limit": "rule_out"}})
        self.assertEqual(Search(folder, self.bridge).shortlist()["entries"][0]["verdict"], "miss")
        self.assertEqual(contracts.check("map-scene", own.scene()), [])
        with self.assertRaises(Refused):
            new_search(self.root, "spring-move", "harbor-city", "3000", self.bridge)

    def test_bad_starts_leave_nothing_behind(self):
        for name, city, most in (("../out", "harbor-city", "3000"), ("ok", "atlantis", "3000"), ("ok", "harbor-city", "lots")):
            with self.assertRaises(Refused):
                new_search(self.root, name, city, most, self.bridge)
        self.assertFalse((self.root / "searches").exists())


class ServerTests(Folder):
    def setUp(self):
        super().setUp()
        self.server = Server(self.search, lambda: checks.report(self.bridge, self.root, self.search), 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.port = self.server.server_address[1]

    def ask(self, method, path, body=None, **headers):
        c = HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(c.close)
        raw = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
        c.request(method, path, raw, {**({"Content-Type": "application/json"} if raw else {}), **{k.replace("_", "-"): v for k, v in headers.items()}})
        r = c.getresponse()
        data = r.read()
        return r.status, (json.loads(data) if r.headers["Content-Type"] == "application/json" and data else data), r.headers

    def test_listens_only_here(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_start_does_not_wait_on_a_hostname_lookup(self):
        with mock.patch("socket.getfqdn", side_effect=AssertionError("hostname lookup during bind")):
            server = Server(self.search, lambda: checks.report(self.bridge, self.root, self.search), 0)
            self.addCleanup(server.server_close)
        self.assertEqual(server.server_name, "127.0.0.1")

    def test_state_has_what_the_architecture_promises(self):
        status, state, _ = self.ask("GET", "/api/state")
        self.assertEqual(status, 200)
        self.assertLessEqual({"city", "preferences", "sources", "listings", "commutes", "shortlist", "drafts"}, set(state))
        self.assertEqual(contracts.check("interview", state["interview"]), [])

    def test_other_hosts_and_sites_are_refused(self):
        self.assertEqual(self.ask("GET", "/api/state", Host="evil.example")[0], 403)
        self.assertEqual(self.ask("PUT", "/api/decisions/riverbend-tower%3A5a", {"interest": "passed"}, Origin="https://evil.example")[0], 403)
        self.assertEqual(self.ask("PUT", "/api/decisions/riverbend-tower%3A5a", {"interest": "passed"}, Origin="null")[0], 403)
        self.assertEqual(self.ask("PUT", "/api/decisions/riverbend-tower%3A5a", b'{"interest":"passed"}', Content_Type="text/plain")[0], 415)
        self.assertEqual(self.search.decisions, {})

    def test_the_whole_way_round(self):
        status, reply, _ = self.ask("PUT", "/api/decisions/riverbend-tower%3A5a", {"interest": "visiting"}, Origin=f"http://127.0.0.1:{self.port}")
        self.assertEqual((status, reply["state"]["decisions"]["riverbend-tower:5a"]["interest"]), (200, "visiting"))
        self.assertEqual(self.ask("POST", "/api/drafts", {"kind": "inquiry", "listing_id": "riverbend-tower:5a"})[0], 403)
        prefs = reply["state"]["preferences"]
        self.assertEqual(self.ask("PUT", "/api/preferences", {**prefs, "contact": {**prefs["contact"], "drafts_enabled": True}})[0], 200)
        status, reply, _ = self.ask("POST", "/api/drafts", {"kind": "inquiry", "listing_id": "riverbend-tower:5a"})
        self.assertEqual((status, contracts.check("draft", reply["draft"])), (200, []))
        status, reply, _ = self.ask("PUT", f"/api/drafts/{reply['draft']['id']}", {"status": "sent_by_user"})
        self.assertEqual((status, reply["state"]["drafts"][0]["status"]), (200, "sent_by_user"))
        self.assertEqual(self.ask("GET", "/api/scene?building=riverbend-tower")[0], 200)
        self.assertEqual(self.ask("POST", "/api/refresh", {"now": True})[0], 409)
        answer = {"listing_id": "riverbend-tower:5a", "field": "size.area", "value": 600, "basis": "seen", "learned_on": "2027-01-04"}
        status, reply, _ = self.ask("POST", "/api/resolutions", answer)
        self.assertEqual((status, reply["state"]["disputes"]["riverbend-tower:5a"]["size.area"]["answer"]["says"]), (200, "600 sq ft"))
        self.assertEqual(self.ask("POST", "/api/resolutions", {**answer, "value": "600-650"})[0], 409)
        status, reply, _ = self.ask("POST", "/api/resolutions/remove", {"listing_id": "riverbend-tower:5a", "field": "size.area"})
        self.assertEqual((status, reply["state"]["disputes"]["riverbend-tower:5a"]["size.area"]["answer"]), (200, None))

    def test_bad_requests_get_a_sentence(self):
        for method, path, body in (("GET", "/api/nothing", None), ("POST", "/api/nothing", {}), ("PUT", "/api/drafts/none", {"status": "ready"}), ("PUT", "/api/preferences", b"{"), ("PUT", "/api/preferences", b"[1]")):
            status, reply, _ = self.ask(method, path, body)
            self.assertGreaterEqual(status, 400)
            self.assertLess(status, 500)
            self.assertTrue(reply["error"].endswith("."))

    def test_files_stay_inside_their_folders(self):
        self.assertEqual(self.ask("GET", "/")[0], 200)
        for path in ("/../start.py", "/%2e%2e/start.py", "/visualization/../starter/start.py", "/visualization/%2e%2e/pyproject.toml", "/js/", "/%00", "/visualization/package-lock", "/.gitignore"):
            self.assertEqual(self.ask("GET", path)[0], 404, path)

    def test_page_cannot_reach_the_network(self):
        policy = self.ask("GET", "/")[2]["Content-Security-Policy"]
        self.assertNotRegex(policy, r"https?:|\*|unsafe")
        for path in [*(STARTER / "web").rglob("*.js"), *(STARTER / "web").rglob("*.html"), *(STARTER / "web").rglob("*.css")]:
            self.assertEqual([u for u in re.findall(r"(?:https?:)?//[\w.-]+\.\w+", path.read_text()) if "www.w3.org" not in u], [], path)


class LaunchTests(Folder):
    """The commands a person types, run for real on a free port."""

    def launch(self, *command):
        app = subprocess.Popen([*map(str, command), "--no-open", "--port", "0", "--workspace", str(self.root)], cwd="/", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        stop = threading.Timer(20, app.kill)
        stop.start()
        try:
            said = ""
            for line in app.stdout:
                said += line
                if found := re.search(r"http://127\.0\.0\.1:(\d+)/", line):
                    c = HTTPConnection("127.0.0.1", int(found[1]), timeout=10)
                    c.request("GET", "/api/state")
                    state = json.loads(c.getresponse().read())
                    c.close()
                    return said, state
            return said, None
        finally:
            app.terminate()
            try:
                app.wait(timeout=5)
            except subprocess.TimeoutExpired:
                app.kill()
                app.wait(timeout=5)
            app.stdout.close()
            stop.cancel()

    @unittest.skipIf(sys.platform == "win32", "a shell script")
    def test_double_click_file_opens_the_sample(self):
        said, state = self.launch(STARTER / "Start.command")
        self.assertTrue(state and state["sample"], said)

    def test_own_search_from_the_command_line(self):
        pack = self.root / "cities" / "harbor-city"
        pack.mkdir(parents=True)
        shutil.copyfile(STARTER.parent / "examples" / "harbor-city" / "city.json", pack / "city.json")
        start = (sys.executable, "-B", STARTER / "start.py")
        new = (*start, "--new", "spring-move", "--city", "harbor-city", "--most", "3000")
        self.assertIsNone(self.launch(*new)[1]["sample"])
        self.assertIn("already a search", self.launch(*new)[0])
        self.assertEqual(self.launch(*start, "--search", "spring-move")[1]["preferences"]["id"], "spring-move")
        self.assertIn("not ready to open", self.launch(*start, "--search", "nope")[0])


class WholeSearchTests(Folder):
    """A search of one's own from nothing, in an invented city, using only the commands and files a person would."""

    def start(self, *args, ok=0):
        done = subprocess.run([sys.executable, "-B", STARTER / "start.py", "--workspace", self.root, *map(str, args)], capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, ok, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def test_from_an_empty_folder_to_a_draft(self):
        pack = self.root / "cities" / "harbor-city"
        pack.mkdir(parents=True)
        shutil.copyfile(STARTER.parent / "examples" / "harbor-city" / "city.json", pack / "city.json")
        today = datetime.now(timezone.utc).date()
        homes, trips, later = (self.root / n for n in ("homes.csv", "trips.csv", "later.csv"))
        homes.write_text("Address,Apt,Asking,Beds,Concession,Fees,Lat,Lng\n1 Pier Street,12C,3000,1,One month free,50,0.012,-30.004\n40 Ropewalk,5,2800,1,,,,\n40 Ropewalk,6,9000,1,,,,\n40 Ropewalk,,not said,,,,,\n")
        self.start("--new", "spring", "--city", "harbor-city", "--most", 3300, "--add-homes", homes, "--exported-at", today - timedelta(days=3), "--column", "Asking=rent.gross")
        folder = self.root / "searches" / "spring"
        search = Search(folder, self.bridge)
        self.assertEqual(len(search.docs["listings"]), 4)

        example = contracts.read(STARTER.parent / "examples" / "harbor-city" / "preferences.json")
        prefs = {**search.docs["preferences"], "people": example["people"], "destinations": example["destinations"][:1], "contact": {**search.docs["preferences"]["contact"], "drafts_enabled": True}}
        search.set_preferences(prefs)
        self.assertEqual({t["note"] for goals in search.trips().values() for t in goals.values()}, {"Not measured"})
        trips.write_text(f"building,destination,legs,slowest,slowest basis,looked up on\n1 Pier St,Clinic,walk 4 > ferry 14 > walk 3,33,missed connection,{today}\n40 Ropewalk,Clinic,walk 4 > subway 2 21,,,{today}\n")
        said = self.start("--search", "spring", "--add-trips", trips)
        self.assertIn("measured 2", said)

        later.write_text("Address,Apt,Asking\n1 Pier Street,12C,3200\n")
        said = self.start("--search", "spring", "--add-homes", later, "--exported-at", today, "--column", "Asking=rent.gross")
        self.assertIn("1 read, 0 new", said)
        for private in ("Pier", "Ropewalk", "Clinic", "3200", "3,200", "harbor"):
            self.assertNotIn(private, said)

        search = Search(folder, self.bridge)
        state = search.state()
        home = next(l for l in state["listings"] if l["unit"] == "12C")
        self.assertEqual([home["rent"][k] for k in ("gross", "concession", "required_fees")], [3200, None, None])
        self.assertTrue(any("One month free" in f["text"] for f in home["flags"]))
        self.assertEqual(state["facts"][home["id"]]["rent.gross"]["observed_at"][:10], today.isoformat())
        entries = {e["listing_id"]: e for e in state["shortlist"]["entries"]}
        gates = {g["key"]: g["result"] for g in entries[home["id"]]["gates"]}
        self.assertEqual((gates["budget"], gates["commute:clinic"], entries[home["id"]]["verdict"]), (True, True, "check"))      # an export alone never confirms a home
        dear = next(l["id"] for l in state["listings"] if l["unit"] == "6")
        self.assertEqual([x["key"] for x in entries[dear]["over_limits"]], ["budget"])      # far over the limit, marked and kept
        self.assertEqual(set(state["provisional"]), set(entries))
        self.assertIn("Provisional: 4 of 4 homes", said)
        self.assertIn("over a rent limit but kept: 1", said)
        self.assertTrue(search.scene(home["building"]["id"])["buildings"])
        # Two files disagree on the lease; the person asks, settles it, and a later file reopens it.
        prefs = search.docs["preferences"]
        search.set_preferences({**prefs, "lease_months": {"min": 12, "max": None, "strength": "must"}})
        lease = lambda: next(g for e in Search(folder, self.bridge).shortlist()["entries"] if e["listing_id"] == home["id"] for g in e["gates"] if g["key"] == "lease")
        for n, months in enumerate(("6 to 12 months", "9 months")):
            later.write_text(f"Address,Apt,Asking,Lease\n1 Pier Street,12C,3200,{months}\n")
            self.start("--search", "spring", "--add-homes", later, "--exported-at", today, "--column", "Asking=rent.gross")
            search = Search(folder, self.bridge)
            if n == 0:
                self.assertIsNone(lease()["result"])
                search.settle({"listing_id": home["id"], "field": "rent.lease_months", "value": "12", "basis": "in_writing", "learned_on": today.isoformat(), "note": "Private answer"})
                self.assertTrue(lease()["result"])
                self.assertIn("settled by you: 1", self.start("--search", "spring", "--summary"))
        self.assertIsNone(lease()["result"])
        self.assertIn("9 months", lease()["note"])
        self.assertIn("your answers open again: 1", self.start("--search", "spring", "--summary"))
        search.unsettle({"listing_id": home["id"], "field": "rent.lease_months"})
        self.assertIs(lease()["result"], False)      # one clear number from the file, and no answer in its way
        search.decide(home["id"], {"interest": "visiting", "note": "Private thought"})
        draft = search.add_draft(home["id"], "tour_request")
        self.assertIn("rent.required_fees", draft["asks"])
        self.assertNotRegex(draft["body"], "Private|Clinic|3,?300|month free")
        self.assertEqual(contracts.check_bundle(folder), [])
        self.assertIn("own search is open", self.start("--check", "--search", "spring", ok=1))

    def test_ruling_out_from_the_command_line(self):
        pack = self.root / "cities" / "harbor-city"
        pack.mkdir(parents=True)
        shutil.copyfile(STARTER.parent / "examples" / "harbor-city" / "city.json", pack / "city.json")
        for name, more, want in (("marked", (), "flag"), ("strict", ("--rule-out-over-limit",), "rule_out")):
            self.start("--new", name, "--city", "harbor-city", "--most", 3300, *more, "--summary")
            self.assertEqual(contracts.read(self.root / "searches" / name / "preferences.json")["budget"]["over_limit"], want)
        self.start("--search", "marked", "--rule-out-over-limit", ok=2)

    def test_commands_that_make_no_sense(self):
        for args in (("--summary",), ("--add-homes", "x.csv"), ("--search", "a", "--check", "--summary"), ("--search", "a", "--add-homes", "x.csv", "--column", "Asking")):
            self.start(*args, ok=2)


class SetupTests(Folder):
    def test_the_guides_city_works(self):
        city = json.loads(re.search(r"```json\n(.*?)```", (STARTER / "README.md").read_text(), re.S)[1])
        pack = self.root / "cities" / city["id"]
        pack.mkdir(parents=True)
        (pack / "city.json").write_text(json.dumps(city))
        own = Search(new_search(self.root, "spring-move", city["id"], "3000", self.bridge), self.bridge)
        report = checks.report(self.bridge, self.root, own, "full")
        self.assertEqual({c["id"] for c in report["checks"] if not c["ok"]}, {"streets-and-timetables", "measured-trips"})
        fix = {c["id"]: c["fix"] for c in report["checks"]}
        self.assertIn("--add-trips", fix["measured-trips"])
        self.assertIn("Nothing here reads them yet", fix["streets-and-timetables"])

    def test_the_guides_tour_of_the_sample_holds(self):
        verdict = lambda id_: next(e for e in self.search.shortlist()["entries"] if e["listing_id"] == id_)["verdict"]
        self.assertEqual(verdict("southside-mews:2"), "miss")
        prefs = json.loads(json.dumps(self.search.docs["preferences"]))
        prefs["destinations"][1]["max_worst_case_minutes"] = 45
        self.search.set_preferences(prefs)
        self.assertNotEqual(verdict("southside-mews:2"), "miss")
        self.assertTrue(self.search.listing("berry-court:3f")["conflicts"])

    def test_report_is_valid_and_honest(self):
        report = checks.report(self.bridge, self.root, self.search)
        self.assertEqual(contracts.check("setup-report", report), [])
        self.assertEqual(report["ready"], {"barebones": not self.bridge.missing, "full": False})
        self.assertTrue(all(c["fix"] for c in report["checks"] if not c["ok"]))

    def test_check_command_writes_nothing(self):
        before = sorted(self.root.rglob("*"))
        done = subprocess.run([sys.executable, "-B", STARTER / "start.py", "--check", "--workspace", self.root], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0 if not self.bridge.missing else 1, done.stderr)
        self.assertIn("To run your own search: not ready", done.stdout)
        self.assertEqual(sorted(self.root.rglob("*")), before)


if __name__ == "__main__":
    unittest.main()
