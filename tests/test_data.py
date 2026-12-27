import csv
import json
import unittest
from collections import Counter
from pathlib import Path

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
        self.assertEqual(
            Counter(int(r["decile"]) for r in rows), {i: 50 for i in range(1, 11)}
        )

    def test_isolation(self):
        for track, n in [("population", 500), ("secu_table", 76)]:
            files = list(Path("data/prepared", track).glob("*.json"))
            self.assertEqual(len(files), n)
            for f in files:
                self.assertEqual(
                    set(json.loads(f.read_text("utf8"))), {"name", "headers", "rows"}
                )
