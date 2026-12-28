import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.diagnostics import R, load
from src.ledger import Ledger


class LedgerTests(unittest.TestCase):
    def test_resume(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = Ledger(root, True)
            answer = {"input": 31, "output": 2, "seconds": 0.5, "action": "A"}
            first.write("call", key="x", result=answer)
            first.stream.close()
            with first.active.open("ab") as f:
                f.write(b'{"event":')
            second = Ledger(root, False)
            self.assertEqual(second.previous, {"x": answer})
            self.assertGreaterEqual(second.elapsed, 0)
            second.finish()
            lines = list(
                map(json.loads, (root / "ledger.jsonl").read_text().splitlines())
            )
            self.assertEqual(
                [r["event"] for r in lines], ["start", "call", "start", "complete"]
            )

    def test_labels(self):
        import csv

        for tr in ("secu_table", "secu_test"):
            with (R / tr / "subjects.csv").open(encoding="utf8") as f:
                labels = {
                    r["platform_uri"]: r["subject_title"] for r in csv.DictReader(f)
                }
            with (R / tr / "cea.csv").open(encoding="utf8") as f:
                for r in csv.DictReader(f):
                    if r["entity_id"] in labels:
                        self.assertIn(
                            labels[r["entity_id"]].replace(chr(8212), chr(8211)),
                            r["entity_name"],
                        )

    def test_stats(self):
        stats = load(R / "robustness.json")
        self.assertEqual(set(stats["manual"]), {"cea", "cta", "cpa"})
        self.assertEqual(len(stats["cost"]), 6)
        self.assertLessEqual(*stats["sample"]["interval"])
        for name, c in stats["cost"].items():
            self.assertEqual(c["tokens"], load(R / name / "usage.json")["tokens"])
