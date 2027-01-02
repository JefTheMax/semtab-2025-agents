import unittest

from scripts.guard import resolve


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
