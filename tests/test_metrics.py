import unittest

from src.metrics import compare, measures


class Score(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(measures(0, 0, 0)["f1"], 0)

    def test_score(self):
        a = (("t", 0), "A")
        b = (("t", 1), "B")
        c = (("t", 2), "C")
        m, e = compare([a, b, c, c], [a, (b[0], "wrong"), (("t", 9), "extra")])
        self.assertEqual(len(e), 2)
        self.assertAlmostEqual(m["f1"], 0.4)
        self.assertEqual(m["duplicates"], 1)
        self.assertEqual(m["unscored"], 1)

    def test_duplicate(self):
        a = (("t", 0), "NIL")
        with self.assertRaises(ValueError):
            compare([a], [a, a])
