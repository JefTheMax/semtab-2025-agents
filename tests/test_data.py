import csv
import json
import unittest
from pathlib import Path

from scripts.download import windows
from src.preprocessing import prepare


class Data(unittest.TestCase):
    def test_clean(self):
        t = prepare(
            "t", ["CWE-ID", "Name"], [["|65*7@", " hello  world "], ["", ""]], True
        )
        self.assertEqual(t["rows"], [["657", "hello world"], ["", ""]])

    def test_sample(self):
        with open("data/mammotab_sample.csv") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 500)
        self.assertEqual(len({r["table"] for r in rows}), 500)
        self.assertEqual({int(r["offset"]) for r in rows}, set(windows(2025)))

    def test_isolation(self):
        for track, n in [("stratified", 500), ("secu_table", 76)]:
            files = list(Path("data/prepared", track).glob("*.json"))
            self.assertEqual(len(files), n)
            for f in files:
                self.assertEqual(
                    set(json.loads(f.read_text("utf8"))), {"name", "headers", "rows"}
                )
