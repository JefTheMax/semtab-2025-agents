import csv
import json
import unittest
import zipfile
from pathlib import Path

from src.export import HEADERS


class Coverage(unittest.TestCase):
    def test_reference(self):
        s = json.loads(Path("results/sampling.json").read_text())
        self.assertEqual(s["corpus"]["count"], 838930)
        self.assertEqual(s["sample"]["count"], 500)
        self.assertEqual(s["missing_targets"], 0)
        self.assertEqual(
            s["sample_gt"]["QID"] + s["sample_gt"]["NIL"],
            len(json.loads(Path("data/ground_truth/mammotab/cea.json").read_text())),
        )

    def test_all_secu(self):
        with zipfile.ZipFile("data/raw/secu_table/secutable.zip") as z:
            files = {
                Path(p).stem
                for p in z.namelist()
                if "/tables/" in p and p.endswith(".csv")
            }
        self.assertEqual(len(files), 1554)
        tagged = set()
        for track, n in [("secu_table", 76), ("secu_test", 1478)]:
            folder = Path("results") / track
            log = json.loads((folder / "decisions.json").read_text())
            tables = {r["table"] for r in log}
            self.assertEqual(len(tables), n)
            self.assertFalse(tables & tagged)
            tagged.update(tables)
            for task in HEADERS:
                with (folder / (task + ".csv")).open(encoding="utf8", newline="") as f:
                    r = csv.reader(f)
                    self.assertEqual(next(r), HEADERS[task])
                    count = 0
                    for row in r:
                        count += 1
                        self.assertEqual(len(row), len(HEADERS[task]))
                        if task == "cpa":
                            self.assertEqual(row[1], "0")
                            self.assertGreater(int(row[2]), 0)
                    if track == "secu_test":
                        self.assertEqual(count, sum(item[task] for item in log))
        self.assertEqual(tagged, files)

    def test_usage(self):
        data = json.loads(Path("results/usage.json").read_text())
        data.pop("secu_raw", None)
        data.pop("mammo_blind", None)
        data["secu_test"] = json.loads(Path("results/secu_test/usage.json").read_text())
        self.assertEqual(sum(a["tables"] for a in data.values()), 2054)
        for record in data.values():
            self.assertGreater(record["calls"] + record["cache_hits"], 0)
            self.assertEqual(record["tokens"], record["input"] + record["output"])
            self.assertEqual(record["seconds"] > 0, record["calls"] > 0)
