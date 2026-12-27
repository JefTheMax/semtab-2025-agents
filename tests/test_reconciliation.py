import csv
import unittest
from collections import Counter
from pathlib import Path

from scripts.diagnostics import R, answers, load
from scripts.reconcile import mapping
from src.tools.sparql import CWE


class Reconciliation(unittest.TestCase):
    def test_subjects(self):
        links = mapping()
        for track in ("secu_table", "secu_test"):
            expected = load(R / "reconciliation.json")[track]
            self.assertEqual(expected["checked"], expected["aligned"])
            with (R / track / "subjects.csv").open() as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), expected["checked"])
            for r in rows:
                self.assertEqual(links[r["platform_uri"]], r["subject_uri"])
                self.assertEqual(r["subject_class"], CWE + "CWE")

    def test_separate_sample(self):
        sample = load(R / "external/sample.json")
        names = {r["table"] for r in sample}
        self.assertEqual(len(names), 20)
        self.assertEqual(
            Counter(r["decile"] for r in sample), Counter({k: 2 for k in range(1, 11)})
        )
        for path in Path("data").glob("*.csv"):
            with path.open() as stream:
                self.assertFalse(names & {r["table"] for r in csv.DictReader(stream)})
        coords = {
            (name, i, j)
            for name in names
            for i, row in enumerate(
                load(Path("data/prepared/external") / (name + ".json"))["rows"]
            )
            for j in range(len(row))
        }
        self.assertEqual(coords, set(dict(answers("external", "cea"))))
        self.assertEqual(len(coords), load(R / "external/metrics.json")["predictions"])

    def test_denominators(self):
        exp = load(R / "experiments.json")
        for key, variants in load(R / "reconciliation.json")["scopes"].items():
            for scope, field in (
                ("known", "after"),
                ("submission", "including_unknown"),
                ("full", "all_rows"),
            ):
                for k, v in variants[scope].items():
                    self.assertEqual(v, exp[key][field][k])

    def test_legacy_only_spelling(self):
        for track in ("secu_table", "secu_test"):
            modern = dict(answers(track, "cta"))
            self.assertEqual(
                {
                    k: CWE + "AplicablePlatform"
                    if q == CWE + "ApplicablePlatform"
                    else q
                    for k, q in modern.items()
                },
                dict(answers(track, "cta", "legacy")),
            )

    def test_abstentions(self):
        for track in ("secu_table", "secu_test"):
            with (R / track / "abstentions.csv").open() as f:
                records = list(csv.DictReader(f))
            actual = {
                (r["table"][:-4], int(r["row"]), int(r["column"])) for r in records
            }
            self.assertEqual(len(actual), len(records))
            if track == "secu_table":
                wanted = {
                    (t, int(i) - 1, int(j)) for t, j, i in load("data/targets/cea.json")
                }
                self.assertEqual(actual, wanted - set(dict(answers(track, "cea"))))
            else:
                self.assertEqual(
                    actual,
                    {
                        (t, i, 0)
                        for t, rows in load(R / track / "unlinked_rows.json").items()
                        for i in rows
                    },
                )
