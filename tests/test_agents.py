import unittest

from src.agents.reviewer import resolve_weakness, revise
from src.tasks.cea import rank
from src.tasks.cpa import relation
from src.tasks.cta import classify
from src.tasks.cve import consistent
from src.tools.search import Index
from src.tools.sparql import LocalGraph


class Agents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = Index(LocalGraph("graphs/sepses"), "secu_table")

    def test_correction(self):
        self.assertEqual(resolve_weakness("a", "b", "a", "R"), "b")
        self.assertEqual(resolve_weakness("a", "b", "a", "A"), "a")

    def test_column_context(self):
        values = ["CVE-2019-8001", "CVE-2019-8002", "CVE-2019-8003"]
        self.assertTrue(consistent(values, 1, values[1]))
        self.assertFalse(consistent(values, 1, "CVE-2020-8002"))
        self.assertFalse(consistent(values, 0, values[0]))

    def test_unknown(self):
        self.assertEqual(rank(self.index, "zxyrtbb", "other", "O")[0], "NIL")

    def test_graph(self):
        self.assertTrue(self.index.by_code["20"].endswith("CWE-20"))
        self.assertEqual(
            classify("Related Weaknesses", self.index)[1], "RelatedWeakness"
        )
        self.assertEqual(
            relation("Common Consequences", self.index)[1], "hasCommonConsequence"
        )

    def test_fuzzy(self):
        class Fake:
            items = {"Q1": ("Alpha", "test")}

            def search(self, *args):
                return [("Q1", 91)]

        self.assertEqual(
            revise(Fake(), "Alphaa", "", "O", ("NIL", "", 0), "A")[0], "Q1"
        )
        self.assertEqual(
            revise(Fake(), "Alphaa", "", "O", ("NIL", "", 0), "R")[0], "NIL"
        )
