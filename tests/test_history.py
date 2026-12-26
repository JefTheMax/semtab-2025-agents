import csv
import json
import unittest

from scripts.history import ASOF, parse
from scripts.snapshot import validate
from scripts.verify import verify_history
from src.llm import Model
from src.preprocessing import fix_spelling
from src.tasks.cea import column_profile
from src.tools.search import Index
from src.tools.sparql import LocalGraph


def example(stamp=ASOF):
    data = dict(
        id="Q42",
        labels={"en": {"value": "Sample"}},
        aliases=[],
        descriptions=[],
        claims={"P31": [{"mainsnak": {"datavalue": {"value": {"id": "Q5"}}}}]},
        sitelinks=[],
    )
    return dict(
        title="Q42",
        revisions=[
            dict(
                timestamp=stamp, revid=7, slots={"main": {"content": json.dumps(data)}}
            )
        ],
    )


class Dates(unittest.TestCase):
    def test_limit(self):
        row = parse("Q42", example())
        validate(row)
        self.assertEqual(row["properties"]["P31"], ["Q5"])
        self.assertEqual(row["timestamp"], ASOF)

    def test_newer(self):
        with self.assertRaises(ValueError):
            parse("Q42", example("2024-07-21T00:00:00Z"))
        row = parse("Q42", example())
        row["timestamp"] = "2026-07-20T23:59:59Z"
        with self.assertRaises(ValueError):
            validate(row)

    def test_absent(self):
        self.assertEqual(
            parse("Q42", {"title": "Q42"})["status"], "no_revision_by_cutoff"
        )
        self.assertEqual(
            parse("Q42", {"title": "Q42", "missing": True})["status"], "missing"
        )

    def test_network(self):
        with self.assertRaises(ValueError):
            Model({"endpoint": "https://example.com/v1"})
        import socket

        from src.offline import local_only

        local_only()
        with self.assertRaises(PermissionError):
            socket.getaddrinfo("example.invalid", 443)

    def test_spelling(self):
        row = {
            "headers": ["CWE-ID", "Name"],
            "rows": [["", "Improper Input Validtion"]],
        }
        self.assertEqual(fix_spelling(row, ["Improper Input Validation"]), 1)
        self.assertEqual(row["rows"][0][0], "")


class DatedGraph(unittest.TestCase):
    def test_every_revision_and_triple(self):
        info = verify_history()
        self.assertGreater(info["entities"], 8948)
        self.assertLessEqual(info["latest"], ASOF)
        self.assertEqual(sum(info["statuses"].values()), info["requested"])

    def test_all_answers_local(self):
        index = Index(LocalGraph("graphs/wikidata"), "mammotab")
        with open("results/mammotab/cea.csv", encoding="utf8") as fp:
            ids = {r["entity_id"] for r in csv.DictReader(fp)} - {"NIL"}
        self.assertFalse(ids - index.items.keys())
        self.assertFalse(ids & index.service_pages)
        self.assertTrue(any(x.get("P31") for x in index.links.values()))
        sample = next(
            name
            for name, qs in index.names.items()
            if len(qs) == 1 and index.links[qs[0]].get("P31")
        )
        self.assertTrue(column_profile(index, [[sample], [sample]])[0])
