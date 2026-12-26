import csv
import json
import unittest
from pathlib import Path

from scripts.evaluate import TRACKS
from src.agents.schema import Ontology
from src.tasks.cea import rank
from src.tasks.cta import scores, shape
from src.tasks.cve import consistent
from src.tools.search import Index
from src.tools.sparql import LocalGraph


class Agents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = Index(LocalGraph("graphs/sepses"), "secu_table")
        cls.ont = Ontology(cls.index.graph)

    def test_column_context(self):
        values = ["CVE-2019-8001", "CVE-2019-8002", "CVE-2019-8003"]
        self.assertTrue(consistent(values, 1, values[1]))
        self.assertFalse(consistent(values, 1, "CVE-2020-8002"))
        self.assertFalse(consistent(values, 0, values[0]))

    def test_unknown(self):
        self.assertEqual(rank(self.index, "zxyrtbb", "other", "O")[0], "NIL")

    def test_graph(self):
        self.assertTrue(self.index.by_code["20"].endswith("CWE-20"))
        info = json.loads(Path("results/taxonomy.json").read_text())
        self.assertEqual(len(self.index.graph.store), info["triples"])
        self.assertGreater(info["paths"], 0)
        self.assertEqual(
            len(list(self.index.graph.store.query(info["query"]))), info["paths"]
        )

    def test_schema(self):
        for family, header, task, label in [
            ("CWE", "Related Weaknesses", "cta", "RelatedWeakness"),
            ("CWE", "Common Consequences", "cpa", "hasCommonConsequence"),
            ("CVE", "References", "cpa", "hasReference"),
        ]:
            _, n, u = scores(
                header, "structured", family, self.ont.fields[family][task], task, False
            )[0]
            self.assertEqual(n, label)
            self.assertTrue(self.ont.check(u, task, family)[0])
        fields = self.ont.fields["CVE"]["cta"]
        profile = shape("key", ["CVE-2020-1234"], "CVE")
        self.assertEqual(
            scores("key", profile, "CVE", fields, "cta", True)[0][1], "CVE"
        )
        self.assertFalse(
            self.ont.check(
                self.ont.fields["CWE"]["cpa"]["detectionMethod"], "cpa", "CWE"
            )[0]
        )

    def test_traces(self):
        for name in ("mammotab", "secu_table", "secu_test"):
            folder = Path("results") / name
            calls = json.loads((folder / "calls.json").read_text())
            usage = json.loads((folder / "usage.json").read_text())
            self.assertEqual(usage["calls"] + usage["cache_hits"], len(calls))
            self.assertEqual(
                sum(r["input"] + r["output"] for r in calls.values()), usage["tokens"]
            )

            def check(steps, role):
                self.assertIn(len(steps), (2, 3))
                self.assertTrue(all(calls[k]["role"] == role for k in steps))
                self.assertIn(calls[steps[0]]["action"], "LSP")
                self.assertIn(" -> ", calls[steps[-1]]["message"])
                self.assertNotIn(calls[steps[-1]]["action"], "LSP")

            for table in json.loads((folder / "decisions.json").read_text()):
                check(table["plan"], "annotator")
            changes = 0
            tasks = set()
            with (folder / "reviews.jsonl").open(encoding="utf8") as f:
                for r in map(json.loads, f):
                    check(r["steps"], "reviewer")
                    if "proposal_steps" in r:
                        check(r["proposal_steps"], "annotator")
                    changes += r["before"] != r["after"]
                    tasks.add(r["task"])
            self.assertEqual(changes, usage["corrections"])
            self.assertEqual(
                tasks, {"cea"} if name == "mammotab" else {"cea", "cta", "cpa"}
            )

    def test_holdout(self):
        with open("data/pilot_sample.csv") as f:
            pilot = {r["table"] for r in csv.DictReader(f)}
        with open("data/mammotab_sample.csv") as f:
            extra = {r["table"] for r in csv.DictReader(f) if r["split"] == "holdout"}
        self.assertEqual(len(extra), 180)
        self.assertFalse(extra & pilot)
        self.assertEqual(
            json.loads(Path("results/sampling.json").read_text())["sample"]["deciles"],
            [50] * 10,
        )

    def test_comparison(self):
        exp = json.loads(Path("results/experiments.json").read_text())
        for track, task in TRACKS:
            row = exp[track + "_" + task]
            self.assertEqual(
                row["before"]["correct"] + row["fixed"] - row["regressed"],
                row["after"]["correct"],
            )
            with open(
                f"results/{track}/submission/{task}.csv", encoding="utf8", newline=""
            ) as f:
                self.assertEqual(
                    len(list(csv.DictReader(f))), row["after"]["submitted"]
                )
        for stage in ("before", "after"):
            for key in ("targets", "correct", "submitted"):
                self.assertEqual(
                    sum(exp[s][stage][key] for s in ("development", "holdout")),
                    exp["mammotab_cea"][stage][key],
                )
