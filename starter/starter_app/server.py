"""Serves the page and a small JSON API on this computer only.

Nothing here makes a network request. The page's security policy also stops the browser from loading or sending anything elsewhere.
"""
import json
import socketserver
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from .search import Refused

STARTER = Path(__file__).resolve().parent.parent
FOLDERS = {"": STARTER / "web", "visualization": STARTER.parent / "visualization"}
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".json": "application/json", ".geojson": "application/json", ".svg": "image/svg+xml", ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8", ".wasm": "application/wasm"}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; connect-src 'self'; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
MAX_BODY = 5_000_000


class Handler(BaseHTTPRequestHandler):
    protocol_version, server_version, sys_version = "HTTP/1.1", "starter", ""
    timeout = 60

    def log_message(self, *args):
        pass

    # ---- replies ----------------------------------------------------------------

    def reply(self, code, body, kind="application/json", extra=()):
        self.send_response(code)
        for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                     ("Referrer-Policy", "no-referrer"), ("Cross-Origin-Resource-Policy", "same-origin"), ("Content-Security-Policy", CSP), *extra):
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, doc, code=200):
        self.reply(code, json.dumps(doc, ensure_ascii=False).encode())

    def fail(self, code, message, problems=()):
        self.close_connection = True      # an unread body must not be taken for the next request
        self.json({"error": message, "problems": list(problems)}, code)

    # ---- requests ---------------------------------------------------------------

    def allowed(self):
        """Refuse other host names (DNS rebinding) and other sites' pages (cross-site requests)."""
        port = self.server.server_address[1]
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if self.headers.get("Host") not in hosts:
            return False
        origin = self.headers.get("Origin")
        return origin is None or origin in {f"http://{h}" for h in hosts}

    def handle_one(self, act):
        try:
            if not self.allowed():
                return self.fail(403, "This app only answers its own page.")
            act()
        except Refused as exc:
            self.fail(exc.code, str(exc), exc.problems)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            traceback.print_exc(file=sys.stderr)
            self.fail(500, "Something went wrong here. The terminal window has the details.")

    def do_GET(self):
        self.handle_one(self.get)

    do_HEAD = do_GET

    def do_POST(self):
        self.handle_one(self.post)

    def do_PUT(self):
        self.handle_one(self.put)

    def get(self):
        url = urlsplit(self.path)
        query = {k: v[-1] for k, v in parse_qs(url.query).items()}
        search = self.server.search
        if url.path == "/api/state":
            return self.json(search.state())
        if url.path == "/api/setup":
            return self.json(self.server.setup())
        if url.path == "/api/shapes":
            return self.json(search.shapes())
        if url.path == "/api/scene":
            return self.json(search.scene(query.get("building"), "dusk" if query.get("theme") == "dusk" else "day"))
        if url.path.startswith("/api/"):
            raise Refused("No such address.", 404)
        self.file(unquote(url.path))

    def file(self, path):
        first, _, rest = path.lstrip("/").partition("/")
        root, inside = (FOLDERS[first], rest) if first in FOLDERS and first else (FOLDERS[""], path.lstrip("/") or "index.html")
        if "\0" in path:
            raise Refused("No such file.", 404)
        target = (root / inside).resolve()
        if not target.is_relative_to(root.resolve()) or not target.is_file() or target.suffix not in TYPES:
            raise Refused("No such file.", 404)
        self.reply(200, target.read_bytes(), TYPES[target.suffix])

    def body(self):
        if (self.headers.get("Content-Type") or "").split(";")[0].strip() != "application/json":
            raise Refused("Send JSON.", 415)
        try:
            size = int(self.headers.get("Content-Length", ""))
        except ValueError:
            raise Refused("The request has no length.", 411) from None
        if not 0 < size <= MAX_BODY:
            raise Refused("That is too much text.", 413)
        try:
            doc = json.loads(self.rfile.read(size))
        except ValueError:
            raise Refused("That is not JSON.") from None
        if not isinstance(doc, dict):
            raise Refused("Expected an object.")
        return doc

    def post(self):
        """Adds something. Replies with the new state, so the page never shows a stale list."""
        search, path, doc = self.server.search, urlsplit(self.path).path, self.body()
        if path == "/api/drafts":
            return self.json({"draft": search.add_draft(doc.get("listing_id"), doc.get("kind"), doc.get("follows")), "state": search.state()})
        if path == "/api/imports":
            result = search.add_homes(doc)
            return self.json({"preview": result} if doc.get("preview") else {"result": result, "state": search.state()})
        if path == "/api/trips":
            return self.json({"result": search.add_trips(doc), "state": search.state()})
        if path == "/api/trips/remove":
            search.remove_trip(doc)
            return self.json({"state": search.state()})
        if path == "/api/refresh":
            raise Refused("No source is set up to be read automatically. Add homes from an export, or type them in.", 409)
        if path == "/api/resolutions":
            search.settle(doc)
            return self.json({"state": search.state()})
        if path == "/api/resolutions/remove":
            search.unsettle(doc)
            return self.json({"state": search.state()})
        if path == "/api/sample/reset":
            search.reset()
            return self.json({"state": search.state()})
        raise Refused("No such address.", 404)

    def put(self):
        """Replaces something that exists."""
        search, path, doc = self.server.search, urlsplit(self.path).path, self.body()
        kind, _, id_ = path.removeprefix("/api/").partition("/")
        id_ = unquote(id_)
        if kind == "decisions" and id_:
            search.decide(id_, doc)
        elif kind == "drafts" and id_:
            search.edit_draft(id_, doc)
        elif path == "/api/preferences":
            search.set_preferences(doc)
        else:
            raise Refused("No such address.", 404)
        self.json({"state": search.state()})


class Server(ThreadingHTTPServer):
    daemon_threads, allow_reuse_address = True, sys.platform != "win32"

    def __init__(self, search, setup, port):
        self.search, self.setup = search, setup
        super().__init__(("127.0.0.1", port), Handler)

    def server_bind(self):
        # HTTPServer looks up the bind address's hostname here. On machines with slow or broken
        # local name resolution that lookup can stall for a long time before the server starts.
        # Nothing here reads server_name, so bind directly and name the loopback address.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "127.0.0.1", self.server_address[1]
