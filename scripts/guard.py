"""Reconcile MammoTab choices from agent traces without reading reference labels."""

import gzip
import json
import re

from scripts.complete_graph import PACK
from scripts.snapshot import facts, validate
from src.tools.search import Index, norm
from src.tools.sparql import LocalGraph

from scripts.complete_sample import ROOT
from scripts.validation import predictions, save
from src.export import export


def resolve(initial, proposed, candidates):
    if initial == proposed or not candidates or initial == "NIL":
        return proposed
    best, similarity, score = candidates[0]
    if best == initial and similarity == 100 and all(
        other[2] <= score for other in candidates[1:]
    ):
        return initial
    return proposed


def index():
    graph = LocalGraph("graphs/wikidata")
    with gzip.open(PACK, "rt", encoding="utf8") as f:
        for row in map(json.loads, f):
            validate(row)
            if row["status"] == "ok":
                graph.store.extend(list(facts(row)))
    return Index(graph, "mammotab")


SCORE = re.compile(r"\d{1,3}\s*[-:–]\s*\d{1,3}")
PLACE = re.compile(r"\b(city|town|village|suburb|municipality|district|neighbou?rhood|area of)\b", re.I)
TEAM = re.compile(r"\b(team|club|squad|player|league)\b", re.I)


def conflict(record, choice, plans, idx):
    """Use the agent's column plan and graph evidence, never labels from scoring."""
    if choice == "NIL":
        return ""
    table, (_, column) = record["table"], record["coords"]
    mode = plans[table][str(column)][0]
    desc = idx.items[choice][1]
    fields = {}
    for field in record["context"].split(" | "):
        key, _, text = field.partition("=")
        if key.startswith("col") and key[3:].isdigit():
            fields[int(key[3:])] = text
    if mode == "S" and PLACE.search(desc) and not TEAM.search(desc):
        # A participant next to a score with an opposing participant across it.
        for step in (-1, 1):
            if SCORE.fullmatch(fields.get(column + step, "")) and fields.get(column + 2 * step):
                return "place_in_team_slot"
    facts = idx.links.get(choice, {})
    if record["before"] == "NIL" and "Q5" in facts.get("P31", ()):
        # A near match to a person's name needs independent evidence.
        if choice not in idx.names.get(norm(record["value"]), ()):
            neighbors = {norm(text) for text in fields.values()}
            for prop in ("P27", "P54", "P19", "P20", "P69", "P108"):
                for q in facts.get(prop, ()):
                    if q in idx.items and norm(idx.items[q][0]) in neighbors:
                        return ""
            return "unconfirmed_person"
    return ""


def apply(folder=ROOT, idx=None):
    if idx is None:
        idx = index()
    plans = json.loads((folder / "decisions.json").read_text("utf8"))
    previous, vetoes = [], []
    first = predictions(folder / "before")
    raw = predictions(folder / "reviewer")
    if first.keys() != raw.keys():
        raise ValueError("Different target sets")
    output, retained = [], []
    with (folder / "reviews.jsonl").open(encoding="utf8") as stream:
        for record in map(json.loads, stream):
            key = (record["table"], *record["coords"])
            a, b = first.pop(key), raw.pop(key)
            if (record["before"], record["after"]) != (a["entity_id"], b["entity_id"]):
                raise ValueError(("Trace mismatch", key))
            choice = resolve(record["before"], record["after"], record["candidates"])
            row = b
            if choice != record["after"]:
                row = a
                retained.append([*key, record["after"], choice])
            previous.append([row["table"], *record["coords"], choice, row["entity_name"]])
            reason = conflict(record, choice, plans, idx)
            if reason:
                vetoes.append([*key, choice, "NIL", reason])
                output.append([row["table"], *record["coords"], "NIL", ""])
            else:
                output.append(previous[-1])
    if first or raw:
        raise ValueError("Missing review records")
    export(folder / "exact", "cea", previous)
    save(folder / "conflicts.csv", ["table", "row", "column", "candidate", "final", "reason"], vetoes)
    export(folder, "cea", output)
    save(folder / "retained.csv", ["table", "row", "column", "reviewer", "final"], retained)


if __name__ == "__main__":
    apply()
