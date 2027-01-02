import json
import unittest
from unittest.mock import patch

from scripts.secu_wiki_graph import inputs
from scripts.start_model import device
from scripts.validation import M, R, W, predictions, read
from src.metrics import compare


class Requirements(unittest.TestCase):
    def test_cpu(self):
        self.assertEqual(device(None), ["--device", "none", "-ngl", "0"])
        with patch(
            "scripts.start_model.settings", return_value={"accelerator": "Vulkan"}
        ):
            with self.assertRaises(ValueError):
                device(None)

    def test_known(self):
        stats = read(M / "sample_validation.csv")
        self.assertEqual(len(stats), 500)
        self.assertTrue(all(int(r["known"]) > 0 for r in stats))
        self.assertEqual(sum(int(r["nil"]) for r in stats), 1858)
        truth = {
            (t, str(i), str(j)): q
            for t, i, j, q in json.loads(
                (R.parent / "data/ground_truth/mammotab/cea.json").read_text()
            )
        }
        for stage in ("before", "after"):
            rows = read(M / "evaluated" / f"cea_{stage}.csv")
            keys = [(r["table"][:-4], r["row"], r["column"]) for r in rows]
            self.assertCountEqual(keys, truth.keys())
            actual = compare(
                list(truth.items()), list(zip(keys, [r["entity_id"] for r in rows]))
            )[0]
            ref = json.loads((R / "experiments.json").read_text())["mammotab_cea"][
                stage
            ]
            for k in ("correct", "targets", "precision", "recall", "f1"):
                self.assertEqual(actual[k], ref[k])

    def test_wiki(self):
        targets = {(t, i, j) for t, i, j, *_ in inputs()}
        self.assertEqual(len(targets), 1038)
        self.assertEqual(set(predictions(W)), targets)
        self.assertEqual(set(predictions(W / "before")), targets)
        rows = read(R / "secu_table/all_tables_coverage.csv")
        self.assertEqual(len(rows), 1554)
        self.assertEqual(sum(int(r["wikidata_targets"]) for r in rows), len(targets))
        x = json.loads((W / "metrics.json").read_text())
        self.assertEqual(
            x["after"]["correct"] - x["before"]["correct"], x["fixed"] - x["regressed"]
        )
