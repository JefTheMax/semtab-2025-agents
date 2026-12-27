import csv
import json
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.unseen import read_tables


class ContextTests(unittest.TestCase):
    def test_input_modes(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            (path / "one.csv").write_text(
                'Name,City\n"Smith, Ann",Rome\n', encoding="utf8"
            )
            self.assertEqual(next(read_tables(path))["rows"], [["Smith, Ann", "Rome"]])
            self.assertEqual(len(next(read_tables(path, True))["rows"]), 2)

    def test_samples(self):
        folder = Path("results/secu_test")
        tables = {
            r["table"]
            for r in json.loads((folder / "decisions.json").read_text())
            if r["family"] == "CVE"
        }
        with (folder / "reviews.jsonl").open() as f:
            seen = Counter(
                (r["table"], r["sample"]) for r in map(json.loads, f) if "sample" in r
            )
        self.assertEqual({t for t, k in seen}, tables)
        self.assertEqual(set(seen.values()), {1})

    def test_platforms(self):
        with open("results/sepses_mapping.csv") as f:
            data = {r["uri"].split("#")[-1]: r for r in csv.DictReader(f)}
        for k in ("CWE", "ApplicablePlatform", "hasApplicablePlatform"):
            self.assertEqual(data[k]["declared_in_local_schema"], "1")
            self.assertEqual(data[k]["observed_triples"], "985")
        for tr in ("secu_table", "secu_test"):
            with open(f"results/{tr}/subjects.csv", encoding="utf8") as f:
                self.assertTrue(all(r["subject_title"] for r in csv.DictReader(f)))
