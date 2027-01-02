import json
import unittest
from unittest.mock import Mock, patch

from scripts.complete_sample import ROOT
from scripts.context_audit import inspect
from scripts.validation import R, W
from src.agents.contextual import verify


class Contextual(unittest.TestCase):
    @patch("src.agents.contextual.describe", side_effect=lambda idx, q: "label " + q)
    def test_keep_outside(self, describe):
        s = Mock()
        s.ask.side_effect = lambda role, msg, options: msg.split("Initial: ")[1][0]
        final, choice, menu = verify(
            s,
            None,
            "Wrap-around Error",
            "Description=Example",
            "Q3",
            [("Q1", 94), ("Q2", 92), ("Q3", 89)],
        )
        self.assertEqual(final, "Q3")
        self.assertCountEqual(menu.values(), ["Q3", "NIL", "Q1", "Q2"])
        self.assertIn("label Q3", s.ask.call_args.args[2][choice])

    @patch("src.agents.contextual.describe", side_effect=lambda idx, q: q)
    def test_keep_nil(self, describe):
        s = Mock()
        s.ask.side_effect = lambda role, msg, options: msg.split("Initial: ")[1][0]
        final, _, menu = verify(s, None, "Example", "col1=Example", "NIL", [("Q1", 87)])
        self.assertEqual(final, "NIL")
        self.assertCountEqual(menu.values(), ["NIL", "Q1"])

    def test_saved_menus(self):
        audit = json.loads((R / "context_audit.json").read_text())
        for p in (ROOT, W):
            self.assertEqual(inspect(p), audit[p.name])
            self.assertGreater(audit[p.name]["reviewed"], 0)

    def test_mammo_context(self):
        calls = json.loads((ROOT / "calls.json").read_text())
        requests = [v["message"] for v in calls.values() if v["role"] == "reviewer"]
        self.assertTrue(requests)
        self.assertTrue(
            all("Context: column=" in s and "Initial:" in s for s in requests)
        )
        self.assertTrue(
            any(
                "beside" in v["message"]
                for v in calls.values()
                if v["role"] == "annotator"
            )
        )
