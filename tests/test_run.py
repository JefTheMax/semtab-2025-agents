import csv
import json
import unittest
from pathlib import Path

from scripts.evaluate import evaluate


class Experiment(unittest.TestCase):
    def test_recalculate(self):
        metrics = json.loads(Path("results/metrics.json").read_text())
        for key, reference in metrics.items():
            track, task = key.rsplit("_", 1)
            self.assertEqual(evaluate(track, task)[0], reference)

    def test_every_cell(self):
        with open("results/mammotab/cea.csv", encoding="utf8", newline="") as f:
            rows = list(csv.DictReader(f))
        from src.orchestrator import tables

        expected = {
            (t["name"] + ".csv", i, j)
            for t in tables("mammotab")
            for i, row in enumerate(t["rows"])
            for j in range(len(row))
        }
        self.assertEqual(len(rows), len(expected))
        self.assertEqual(
            {(r["table"], int(r["row"]), int(r["column"])) for r in rows}, expected
        )
        self.assertEqual(len({r["table"] for r in rows}), 500)
        self.assertTrue(
            all(
                r["entity_id"] == "NIL"
                or (r["entity_id"].startswith("Q") and r["entity_name"])
                for r in rows
            )
        )

    def test_secu(self):
        for task in ["cea", "cta", "cpa"]:
            with open("results/secu_table/" + task + ".csv", encoding="utf8") as f:
                names = {row["table"] for row in csv.DictReader(f)}
            self.assertEqual(len(names), 76, task)
