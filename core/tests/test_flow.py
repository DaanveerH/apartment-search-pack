import ast
import io
import json
import socket
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from aptsearch import contracts
from core.__main__ import demo, main
from core.tests.support import ROOT

NETWORK = {"socket", "ssl", "urllib", "http", "smtplib", "ftplib", "imaplib", "poplib", "asyncio", "subprocess", "webbrowser", "requests", "ctypes"}


class Flow(unittest.TestCase):
    def test_the_demo_makes_a_valid_bundle_without_a_network(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(socket, "socket", side_effect=AssertionError("network used")):
            docs = demo(Path(d) / "out", say=lambda line: None)
            self.assertEqual(contracts.check_bundle(Path(d) / "out"), [])
        self.assertEqual(docs["shortlist"]["entries"][0]["verdict"], "fit")
        self.assertEqual([r["destination_id"] for r in docs["map-scene"]["routes"]], ["clinic"])

    def test_the_demo_is_repeatable(self):
        first, second = (json.dumps(demo(say=lambda line: None), sort_keys=True) for _ in range(2))
        self.assertEqual(first, second)

    def test_core_imports_nothing_that_reaches_out(self):
        for path in (ROOT / "core").glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text())):
                found = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
                for name in found:
                    self.assertNotIn(name.split(".")[0], NETWORK | {"starter", "adapters"}, path.name)

    def test_check_file(self):
        with tempfile.TemporaryDirectory() as d, redirect_stdout(io.StringIO()) as said:
            path = Path(d) / "homes.csv"
            path.write_text("address,unit,rent\n1 Pier St,2,$900/week\n")
            city = str(ROOT / "examples/harbor-city/city.json")
            codes = [main(["check-file", str(path), "--city", city, *more]) for more in ([], ["--exported-at", "2020-01-01"])]
        self.assertEqual(codes, [1, 0])
        self.assertIn("Say when homes.csv was exported", said.getvalue())
        self.assertIn("1 home(s) read", said.getvalue())
        self.assertIn("not a monthly amount", said.getvalue())
