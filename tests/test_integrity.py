import csv
import json
import unittest
from pathlib import Path

from scripts.cve_index import VOCAB
from scripts.diagnostics import answers, cta_checks, detail_mammo
from scripts.portable import members
from scripts.verify import inputs
from src.agents.schema import Ontology, compatible
from src.metrics import measures
from src.tools.sparql import LocalGraph


def read(p):
    return json.loads(Path(p).read_text(encoding="utf8"))


class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ont = Ontology(LocalGraph("graphs/sepses"))

    def test_range(self):
        self.assertTrue(
            compatible(self.ont, VOCAB + "hasReference", "CVE", "Reference")
        )
        self.assertFalse(compatible(self.ont, VOCAB + "reference", "CVE", "Reference"))
        self.assertTrue(compatible(self.ont, VOCAB + "reference", "CVE", ""))

    def test_outputs_consistent(self):
        for track in ["secu_table", "secu_test"]:
            families = {
                r["table"]: r["family"]
                for r in read("results/" + track + "/decisions.json")
            }
            classes = dict(answers(track, "cta"))
            for (t, i, j), u in answers(track, "cpa"):
                self.assertEqual(i, 0)
                typ = classes.get((t, j), "").split("#")[-1]
                self.assertTrue(
                    compatible(self.ont, u, families[t], typ), (t, j, typ, u)
                )

    def test_graph_evidence(self):
        log = read("results/taxonomy.json")
        self.assertGreater(log["legacy"]["shared"], 0)
        self.assertGreater(log["legacy"]["renamed"], 0)
        for prop in ["hasReference", "referenceUrl"]:
            self.assertGreater(log["counts"][VOCAB + prop], 0)
            self.assertEqual(
                len(list(self.ont.graph.query(f"?s <{VOCAB + prop}> ?o"))),
                log["counts"][VOCAB + prop],
            )

    def test_strict_labels(self):
        diag = cta_checks()
        self.assertEqual(diag, read("results/diagnostics.json")["cta"])
        metrics = read("results/metrics.json")["secu_table_cta"]
        for k, v in diag["strict"].items():
            self.assertEqual(metrics[k], v)
        self.assertAlmostEqual(measures(3, 4, 5)["f1"], 2 / 3)

    def test_sample_diagnostics(self):
        v = detail_mammo()
        self.assertEqual(v["all"], read("results/diagnostics.json")["mammotab"]["all"])
        self.assertEqual([x["tables"] for x in v["deciles"].values()], [50] * 10)
        self.assertLessEqual(v["all"]["f1"], v["all"]["ceiling"])
        self.assertEqual(
            v["all"]["targets"], sum(d["targets"] for d in v["deciles"].values())
        )

    def test_preprocessing_summary(self):
        previous = read("results/secu_table/cleaned.json")
        for track in ("secu_table", "secu_test"):
            records = read(f"results/{track}/decisions.json")
            with open(
                f"results/{track}/coverage.csv", encoding="utf8", newline=""
            ) as f:
                table = {r["table"]: r for r in csv.DictReader(f)}
            self.assertEqual(len(records), len(table))
            for r in records:
                t = r["table"]
                self.assertEqual(int(table[t]["modified_cells"]), r["cleaned"])
                self.assertGreaterEqual(int(table[t]["no_key_or_match"]), 0)
                if track == "secu_test":
                    self.assertEqual(
                        sum(
                            int(table[t][k])
                            for k in ("reserved", "empty_key", "rejected", "other_gaps")
                        ),
                        int(table[t]["missing_cea"]),
                    )
                if track == "secu_table":
                    self.assertEqual(r["cleaned"], previous[t])
                log = Path("data/cleaning", track, t + ".json")
                if log.exists():
                    self.assertEqual(len(read(log)), r["cleaned"])

    def test_resolutions(self):
        for track in ("secu_table", "secu_test", "mammotab"):
            with open(f"results/{track}/reviews.jsonl") as f:
                for r in map(json.loads, f):
                    if r.get("preserve_key"):
                        self.assertEqual(r["after"], r["original"])
                    if r.get("strong") is False and not r["original"]:
                        self.assertFalse(r["after"])
                    if (
                        r["reason"]
                        == "unique compatible term with observed graph instances"
                    ):
                        self.assertEqual(r["after"], r["graph_choice"])
                        self.assertFalse(r["stable"])
                    if r["reason"] == "SPARQL type and column consensus":
                        self.assertEqual([r["after"]], r["typed"])

    def test_package(self):
        paths = set(members())
        self.assertFalse({p.as_posix() for p in inputs()} - paths)
        self.assertIn("results/history/wikidata-20240720.jsonl.gz", paths)
        self.assertFalse(
            any(
                p.startswith(("results/cache/", "data/cleaning/", ".git/"))
                for p in paths
            )
        )
