"""Reconcile MammoTab choices from agent traces without reading reference labels."""

import json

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


def apply(folder=ROOT):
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
            output.append([row["table"], *record["coords"], choice, row["entity_name"]])
    if first or raw:
        raise ValueError("Missing review records")
    export(folder, "cea", output)
    save(folder / "retained.csv", ["table", "row", "column", "reviewer", "final"], retained)


if __name__ == "__main__":
    apply()
