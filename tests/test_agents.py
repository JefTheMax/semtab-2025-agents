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
                self.assertNotIn(calls[steps[-1]]["action"], "LSPV")

            for table in json.loads((folder / "decisions.json").read_text()):
                check(table["plan"], "annotator")
            changes = 0
            tasks = set()
            with (folder / "reviews.jsonl").open(encoding="utf8") as f:
                for r in map(json.loads, f):
                    if r["verified"]:
                        check(r["steps"], "reviewer")
                        self.assertIn(r["repeat"], calls)
                        self.assertGreaterEqual(len(r["order"]), 2)
                        if not r["stable"]:
                            self.assertIn("extra_sparql", r)
                        if (
                            not r["stable"]
                            and "tie_break" not in r
                            and "strong" not in r
                            and not r.get("graph_choice")
                            and r.get("reason")
                            not in (
                                "SPARQL type and column consensus",
                                "context score margin after disagreement",
                            )
                        ):
                            self.assertEqual(r["before"], r["after"])
                    else:
                        if r.get("sample") == "no_candidate":
                            check(r["steps"], "reviewer")
                            self.assertEqual(calls[r["steps"][-1]]["action"], "N")
                            self.assertFalse(r["after"])
                        else:
                            self.assertFalse(r["steps"])
                        self.assertFalse(r["alternatives"])
                    if r["reason"] == "context score margin after disagreement":
                        best, sim, score = r["alternatives"][0]
                        self.assertEqual(best, r["after"])
                        self.assertGreaterEqual(sim, 95)
                        self.assertGreaterEqual(score, 108)
                        if len(r["alternatives"]) > 1:
                            self.assertGreaterEqual(score - r["alternatives"][1][2], 8)
                    if r.get("proposal_steps"):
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
        with open("data/previous.csv") as f:
            previous = {r["table"] for r in csv.DictReader(f)}
        with open("data/population.csv") as f:
            current = {r["table"] for r in csv.DictReader(f)}
        self.assertFalse(current & (previous | pilot))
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
                    len(list(csv.DictReader(f))), row["official_coordinates"]
                )
        for stage in ("before", "after"):
            for key in ("targets", "correct", "submitted"):
                self.assertEqual(
                    sum(exp[s][stage][key] for s in ("development", "holdout")),
                    exp["mammotab_cea"][stage][key],
                )
