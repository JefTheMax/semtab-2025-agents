import csv
import json
import unittest
from collections import Counter, defaultdict
from unittest.mock import patch

from scripts.complete_sample import GOLD, ROOT, TARGET
from scripts.secu_wiki_graph import inputs
from scripts.validation import R, W, predictions, read
from src.agents.schema import Ontology, annotate
from src.orchestrator import tables
from src.tools.sparql import LocalGraph


class FinalStudy(unittest.TestCase):
    def test_complete(self):
        coords = [tuple(r) for r in json.loads(TARGET.read_text())]
        truth = json.loads(GOLD.read_text())
        self.assertEqual(len(coords), len(set(coords)))
        self.assertCountEqual(coords, [tuple(r[:3]) for r in truth])
        self.assertFalse(any(r[-1] == "UNKNOWN" for r in truth))
        for folder in [ROOT, ROOT / "before"]:
            self.assertEqual(predictions(folder).keys(), set(coords))
        status = read(ROOT / "sample_validation.csv")
        self.assertEqual(len(status), 500)
        self.assertEqual(
            Counter(int(r["decile"]) for r in status), {k: 50 for k in range(1, 11)}
        )
        self.assertTrue(
            all(int(r["unknown"]) == 0 and int(r["known"]) > 0 for r in status)
        )

    def test_clean_inputs(self):
        traces = {
            (r["table"], *r["coords"]): r
            for r in map(
                json.loads, (W / "reviews.jsonl").read_text("utf8").splitlines()
            )
        }
        plans = json.loads((W / "decisions.json").read_text())
        calls = json.loads((W / "calls.json").read_text())
        self.assertEqual(len(plans), 75)
        totals = Counter()
        for t, i, j, v, h, row in inputs():
            r = traces[t, i, j]
            self.assertEqual(r["value"], v)
            self.assertIn("context", r)
            self.assertTrue(plans[t]["steps"])
            self.assertTrue(
                all(calls[key]["role"] == "annotator" for key in plans[t]["steps"])
            )
            if len(r["candidates"]) > 1 or (r["candidates"] and r["before"] == "NIL"):
                self.assertEqual(calls[r["steps"][-1]]["role"], "reviewer")
            totals[t] += 1
        self.assertEqual(dict(totals), {t: p["count"] for t, p in plans.items()})
        self.assertEqual(
            sum(int(r["modified"]) for r in read(W / "cell_audit.csv")), 122
        )

    def test_baseline_without_reviewer(self):
        # Rebuild both schema files from initial CEA alone. No model or final CSV is accessed.
        from scripts.replay import Recorded
        from src.agents.annotator import Session

        folder = R / "secu_table"
        model = Recorded(folder)

        class Locked:
            steps = []
            loop = Session.loop

            def ask(self, role, context, options):
                if role != "annotator":
                    raise AssertionError("Reviewer in baseline")
                msg = context + "\n" + " ".join(k + "=" + v for k, v in options.items())
                return model.replay(role, msg, options)["action"]

        session = Locked()
        links = defaultdict(list)
        with (folder / "before/cea.csv").open(encoding="utf8", newline="") as f:
            rows = csv.reader(f)
            next(rows)
            for t, *r in rows:
                links[t].append(r)
        ont = Ontology(LocalGraph("graphs/sepses"))
        output = defaultdict(list)
        with patch(
            "src.agents.schema.review", side_effect=AssertionError("review not allowed")
        ):
            for t in tables("secu_table"):
                name = t["name"] + ".csv"
                a = defaultdict(list)
                a["cea"] = links[name]
                annotate(session, ont, t, "CWE", a, None, initial_only=True)
                for task in ("cta", "cpa"):
                    output[task].extend([[name, *map(str, r)] for r in a[task]])
        for task in ("cta", "cpa"):
            self.assertEqual(
                output[task],
                [list(r.values()) for r in read(folder / "before" / (task + ".csv"))],
            )

    def test_deltas(self):
        scores = json.loads((R / "final.json").read_text())
        self.assertEqual(len(scores), 5)
        for s in scores.values():
            self.assertEqual(s["before"]["targets"], s["after"]["targets"])
            self.assertEqual(
                s["after"]["correct"] - s["before"]["correct"],
                s["fixed"] - s["regressed"],
            )
        self.assertEqual(len(read(R / "secu_table/isolated_pairs.csv")), 754)
