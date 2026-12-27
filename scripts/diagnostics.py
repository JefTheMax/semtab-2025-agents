"""Диагностика после завершения аннотирования. Никогда не изменяет исходные метки."""

import csv
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from scripts.submission import coordinates
from src.agents.schema import Ontology, canonical, compatible
from src.metrics import measures
from src.tools.sparql import CWE, LocalGraph

R = Path("results")


def read(path):
    return Path(path).read_text(encoding="utf8")


def load(path):
    return json.loads(read(path))


def answers(track, task, stage=""):
    with (R / track / stage / (task + ".csv")).open(encoding="utf8", newline="") as f:
        rows = csv.reader(f)
        next(rows)
        for file, *ix, q, label in rows:
            yield (Path(file).stem, *map(int, ix)), q


def detail_mammo():
    result = dict(answers("mammotab", "cea"))
    ids = {
        r["qid"]
        for r in csv.DictReader(read(R / "history/revisions.csv").splitlines())
        if r["status"] == "ok" and r["disambiguation"] == "0"
    }
    meta = {r["table"]: r for r in load(R / "mammotab/decisions.json")}
    counts = defaultdict(Counter)
    checked = set()
    with (R / "mammotab/reviews.jsonl").open() as f:
        for r in map(json.loads, f):
            if r["verified"]:
                checked.add((r["table"], *r["coords"]))
    for t, i, j, q in load("data/ground_truth/mammotab/cea.json"):
        k = t, i, j
        b = counts[t]
        b["targets"] += 1
        b["correct"] += q == result[k]
        b["nil"] += q == "NIL"
        b["possible"] += q == "NIL" or q in ids
        b["reviewed"] += k in checked
        b["reviewed_false_nil"] += k in checked and result[k] == "NIL" and q != "NIL"
    deciles = defaultdict(list)
    with open("data/population.csv") as f:
        for rec in csv.DictReader(f):
            deciles[int(rec["decile"])].append(rec["table"])

    def group(names):
        acc = Counter()
        for t in names:
            acc.update(counts[t])
        a = acc["targets"]
        return dict(
            acc,
            tables=len(names),
            median_rows=statistics.median(meta[t]["rows"] for t in names),
            median_columns=statistics.median(meta[t]["columns"] for t in names),
            f1=acc["correct"] / a if a else 0,
            ceiling=acc["possible"] / a if a else 0,
            macro=statistics.mean(
                counts[t]["correct"] / counts[t]["targets"]
                for t in names
                if counts[t]["targets"]
            ),
        )

    return dict(
        all=group(meta),
        deciles={k: group(names) for k, names in sorted(deciles.items())},
    )


def gap_causes():
    from scripts.secu_test import inputs

    missing = load(R / "secu_test/unlinked_rows.json")
    result = defaultdict(Counter)
    for t in inputs():
        key = t["name"]
        for i in missing.get(key, []):
            r = t["rows"][i]
            text = r[2].upper() if len(r) > 2 else ""
            if not r or not r[0]:
                reason = "empty_key"
            elif "Votes" in t["headers"] and "RESERVED" in text:
                reason = "reserved"
            elif "Votes" in t["headers"] and "REJECT" in text:
                reason = "rejected"
            else:
                reason = "other"
            result[key][reason] += 1
    return result


def secu(track, ontology):
    labeled = track == "secu_table"
    stats = {r["table"]: r for r in load(R / track / "decisions.json")}
    calls = load(R / track / "calls.json")
    strategies = Counter(calls[r["plan"][-1]]["action"] for r in stats.values())
    links = Counter()
    types = dict(answers(track, "cta"))
    pairs = dict(answers(track, "cpa"))
    for (t, i, j), u in pairs.items():
        cls = types.get((t, j), "").split("#")[-1]
        if not compatible(ontology, u, stats[t]["family"], cls):
            raise ValueError((t, i, j, cls, u))
        if cls:
            links["typed_pairs"] += 1
        if cls == "Reference":
            links["reference_pairs"] += 1
    targets = (
        {
            task: Counter(k[0] for k in coordinates(track, task))
            for task in ("cea", "cta", "cpa")
        }
        if labeled
        else {}
    )
    scope = {
        task: Counter(k[0] for k, q in answers(track, task, "submission"))
        for task in targets
    }
    reasons = defaultdict(Counter)
    gold = (
        {
            (t, int(i) - 1, int(j)): v
            for t, j, i, v in load("data/ground_truth/secu_table/cea.json")
        }
        if labeled
        else {}
    )
    proof = Counter()
    with (R / track / "reviews.jsonl").open() as f:
        for r in map(json.loads, f):
            if not r["after"]:
                reasons[r["table"]][
                    r["task"] + ("_no_candidate" if not r["verified"] else "_abstain")
                ] += 1
            if "tie_break" in r:
                proof["rechecked"] += 1
                proof["accepted"] += bool(r["after"])
                if labeled and r["after"]:
                    proof["correct"] += gold[(r["table"], *r["coords"])] == r["after"]
            proof["key_protected"] += bool(r.get("preserve_key"))
    gaps = defaultdict(Counter) if labeled else gap_causes()
    with (R / track / "coverage.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "table",
                "family",
                "rows",
                "columns",
                "modified_cells",
                "cea",
                "cta",
                "cpa",
                "missing_cea",
                "missing_cta",
                "missing_cpa",
                "no_key_or_match",
                "abstain_cea",
                "abstain_cta",
                "abstain_cpa",
                "no_class",
                "no_predicate",
                "pair_applicable",
                "reserved",
                "empty_key",
                "rejected",
                "other_gaps",
            ]
        )
        for t, r in stats.items():
            missing = (
                [targets[task][t] - scope[task][t] for task in targets]
                if labeled
                else [r["rows"] - r["cea"], "", ""]
            )
            c = reasons[t]
            w.writerow(
                [
                    t,
                    r["family"],
                    r["rows"],
                    r["columns"],
                    r["cleaned"],
                    r["cea"],
                    r["cta"],
                    r["cpa"],
                    *missing,
                    missing[0] - c["cea_abstain"],
                    c["cea_abstain"],
                    c["cta_abstain"],
                    c["cpa_abstain"],
                    c["cta_no_candidate"],
                    c["cpa_no_candidate"],
                    int(r["columns"] > 1),
                    *[
                        gaps[t][k] if not labeled else ""
                        for k in ("reserved", "empty_key", "rejected", "other")
                    ],
                ]
            )
    return dict(
        gaps=sum(gaps.values(), Counter()),
        no_link_gaps=sum(
            (gaps[t] for t, r in stats.items() if not r["cea"]), Counter()
        ),
        compatible=links,
        strategies=strategies,
        evidence=proof,
        modified_cells=sum(r["cleaned"] for r in stats.values()),
    )


def cta_checks():
    gold = {(t, int(i)): q for t, i, q in load("data/ground_truth/secu_table/cta.json")}
    pred = dict(answers("secu_table", "cta", "submission"))
    notes = []
    for k, v in gold.items():
        if v == pred.get(k):
            continue
        h = load(Path("data/prepared/secu_table") / (k[0] + ".json"))["headers"]
        notes.append(
            dict(
                table=k[0],
                column=k[1],
                header=h[k[1]],
                expected=v,
                actual=pred.get(k),
                equivalent=bool(
                    v == CWE + "AplicablePlatform"
                    and pred.get(k) == CWE + canonical("AplicablePlatform")
                ),
            )
        )
    n = sum(pred.get(k) == v for k, v in gold.items())
    return dict(
        strict=measures(n, len(pred), len(gold)),
        spelling_only=measures(
            n + sum(r["equivalent"] for r in notes), len(pred), len(gold)
        ),
        mismatches=notes,
    )


def main():
    ontology = Ontology(LocalGraph("graphs/sepses"))
    output = dict(mammotab=detail_mammo(), cta=cta_checks())
    for track in ("secu_table", "secu_test"):
        output[track] = secu(track, ontology)
    (R / "diagnostics.json").write_text(json.dumps(output, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
