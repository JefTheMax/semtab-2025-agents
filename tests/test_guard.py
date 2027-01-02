import unittest

from types import SimpleNamespace

from scripts.guard import conflict, resolve


class GuardTests(unittest.TestCase):
    def test_exact_top_even_on_tie(self):
        for proposed in ("NIL", "Q2"):
            self.assertEqual(resolve("Q1", proposed, [["Q1", 100, 105], ["Q2", 100, 105]]), "Q1")

    def test_alternative_with_stronger_evidence(self):
        self.assertEqual(resolve("Q1", "Q2", [["Q2", 98, 111], ["Q1", 100, 105]]), "Q2")

    def test_fuzzy_result_can_be_rejected(self):
        self.assertEqual(resolve("Q1", "NIL", [["Q1", 98, 126]]), "NIL")

    def test_recovery_from_nil(self):
        self.assertEqual(resolve("NIL", "Q2", [["Q2", 90, 90]]), "Q2")

    def test_no_candidates(self):
        self.assertEqual(resolve("NIL", "NIL", []), "NIL")


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.idx = SimpleNamespace(
            items={"Q1": ("River", "town in England"), "Q2": ("Ann", "athlete")},
            links={"Q2": {"P31": {"Q5"}, "P19": {"Q1"}}},
            names={"ann": ["Q2"]},
        )
        self.plan = {"x": {"1": ["S"]}}
        self.record = dict(table="x", coords=[0, 1], before="NIL",
                           context="col2=3 : 2 | col3=Away", value="Anne")

    def test_competitor(self):
        self.assertEqual(conflict(self.record, "Q1", self.plan, self.idx), "place_in_team_slot")
        self.idx.items["Q1"] = ("River", "football club in a town")
        self.assertFalse(conflict(self.record, "Q1", self.plan, self.idx))

    def test_no_opponent_or_wrong_topic(self):
        self.assertFalse(conflict(dict(self.record, context="col2=1-0"), "Q1", self.plan, self.idx))
        self.plan["x"]["1"] = ["G"]
        self.assertFalse(conflict(self.record, "Q1", self.plan, self.idx))

    def test_name_evidence(self):
        self.assertEqual(conflict(self.record, "Q2", self.plan, self.idx), "unconfirmed_person")
        for record in (dict(self.record, value="Ann"), dict(self.record, context="col0=River"),
                       dict(self.record, before="Q2")):
            self.assertFalse(conflict(record, "Q2", self.plan, self.idx))
