"""Дополнительные проверки независимости экспериментов и координат."""

import csv
import io
import json
import unittest
import zipfile
from pathlib import Path

from scripts.audit import audit
from scripts.evaluate import TRACKS, evaluate
from scripts.submission import coordinates
from src.orchestrator import tables
from src.preprocessing import clean_record


class Protocol(unittest.TestCase):
    def test_sample_independent(self):
        self.assertEqual(
            Path("data/population.csv").read_bytes(),
            Path("data/mammotab_sample.csv").read_bytes(),
        )
        with open("data/population.csv") as f:
            rows = list(csv.DictReader(f))
        for i in range(1, 11):
            block = [r for r in rows if int(r["decile"]) == i]
            self.assertEqual(sum(r["split"] == "holdout" for r in block), 18)
            self.assertEqual(sum(r["split"] == "development" for r in block), 32)
        allowed = {
            (t["name"], i, j)
            for t in tables("mammotab")
            for i, row in enumerate(t["rows"])
            for j, v in enumerate(row)
        }
        self.assertFalse(coordinates("mammotab", "cea") - allowed)

    def test_isolated_submission(self):
        for track, task in TRACKS:
            scope = coordinates(track, task)
            base = Path("results", track)

            def keys(p):
                with p.open("r", encoding="utf8", newline="") as f:
                    rows = csv.reader(f)
                    next(rows)
                    return {
                        (Path(t).stem, *map(int, ix)): (uri, label)
                        for t, *ix, uri, label in rows
                    }

            full = keys(base / (task + ".csv"))
            self.assertEqual(
                {k: v for k, v in full.items() if k in scope},
                keys(base / "submission" / (task + ".csv")),
            )

    def test_order_replay(self):
        info = json.loads(Path("results/audit.json").read_text())
        for name in [
            "mammotab",
            "mammotab/blind",
            "secu_table",
            "secu_table/uncleaned",
            "secu_test",
        ]:
            self.assertEqual(audit(name), info[name])
            for task in (
                ("cea",) if name.startswith("mammotab") else ("cea", "cta", "cpa")
            ):
                v = info[name][task]
                self.assertEqual(v.get("empty_pool", 0) + v["verified"], v["examined"])
                self.assertEqual(
                    v["first_position"] + v["other_position"], v["verified"]
                )

    def test_no_context(self):
        blind = Path("results/mammotab/blind")
        for t in json.loads((blind / "decisions.json").read_text()):
            self.assertFalse(t["columns_inferred"])
        with (blind / "reviews.jsonl").open(encoding="utf8") as f:
            for row in map(json.loads, f):
                self.assertEqual(row["neighbors"], "")
                self.assertEqual(row["topic"], "O")

    def test_controls(self):
        ref = json.loads(Path("results/experiments.json").read_text())
        for track, task in TRACKS:
            for mode, results in ref[track + "_" + task]["controls"].items():
                self.assertEqual(evaluate(track, task, mode)[0], results)
            self.assertEqual(
                json.loads(Path("results", track, "controls.json").read_text())[
                    "calls"
                ],
                0,
            )

    def test_preprocessing(self):
        t = dict(
            headers=["Name", "Status"], rows=[["beta alpha gamma", "Stabl"], ["", ""]]
        )
        counts = clean_record(t, ["Alpha Beta Gamma"])
        self.assertEqual(t["rows"], [["Alpha Beta Gamma", "Stable"], ["", ""]])
        self.assertEqual(counts["word_order_or_case"], 1)

    def test_secu_dimensions(self):
        csv.field_size_limit(10000000)
        with zipfile.ZipFile("data/raw/secu_table/secutable.zip") as z:
            for group, track in [("ground_truth", "secu_table"), ("test", "secu_test")]:
                manifest = {
                    r["table"]: r
                    for r in json.loads(
                        Path("results", track, "decisions.json").read_text()
                    )
                }
                for n in z.namelist():
                    if "/" + group + "/tables/" in n and n.endswith(".csv"):
                        t = manifest.pop(Path(n).stem)
                        with z.open(n) as f:
                            rs = csv.reader(io.TextIOWrapper(f, encoding="utf-8-sig"))
                            self.assertEqual(len(next(rs)), t["columns"])
                            self.assertEqual(sum(1 for _ in rs), t["rows"])
                self.assertFalse(manifest)
