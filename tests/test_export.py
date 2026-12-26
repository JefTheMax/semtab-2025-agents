import tempfile
import unittest

from src.export import export


class Format(unittest.TestCase):
    def test_bounds(self):
        with tempfile.TemporaryDirectory() as d:
            export(d, "cea", [["t.csv", 0, 0, "NIL", ""]])
            export(d, "cpa", [["t.csv", 0, 1, "p", "label"]])
            for task, row in [
                ("cta", ["t", -1, "x", "a"]),
                ("cpa", ["t", 1, 0, "p", "b"]),
                ("cea", ["t", 0, 1, "Q1"]),
            ]:
                with self.assertRaises(ValueError):
                    export(d, task, [row])
