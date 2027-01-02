"""Scoring only. Both cohorts are kept separate in all outputs."""

import csv
import gzip
import hashlib
import io
import json
import zipfile
from collections import Counter
from pathlib import Path

from scripts.complete_sample import GOLD, ROOT, TARGET
from scripts.snapshot import validate
from scripts.validation import R, W, predictions, read, save
from src.metrics import compare


def inventory(folder):
    records = Counter()
    with gzip.open(folder / "historical.jsonl.gz", "rt", encoding="utf8") as f:
        for r in map(json.loads, f):
            validate(r)
            records[r["status"]] += 1
    return dict(records)


def complete():
    sample = read(ROOT / "sample.csv")
    target = [tuple(k) for k in json.loads(TARGET.read_text())]
    truth = [((t, i, j), q) for t, i, j, q in json.loads(GOLD.read_text())]
    if len(set(target)) != len(target) or Counter(target) != Counter(
        k for k, q in truth
    ):
        raise ValueError("Mismatch between CEA goals and gold coordinates")
    if any(
        q != "NIL" and not (q.startswith("Q") and q[1:].isdigit()) for k, q in truth
    ):
        raise ValueError("Incomplete annotations")
    counts = Counter(t for t, i, j in target)
    nil = Counter(t for (t, i, j), q in truth if q == "NIL")
    if len(counts) != 500 or set(counts) != {r["table"] for r in sample}:
        raise ValueError("Bad sample")
    save(
        ROOT / "sample_validation.csv",
        ["table", "decile", "targets", "known", "qid", "nil", "unknown"],
        (
            [t, r["decile"], counts[t], counts[t], counts[t] - nil[t], nil[t], 0]
            for r in sample
            for t in [r["table"]]
        ),
    )
    known_ids = {
        r["qid"]
        for r in read(R / "history/revisions.csv")
        if r["status"] == "ok" and r["disambiguation"] == "0"
    }
    with gzip.open(ROOT / "historical.jsonl.gz", "rt", encoding="utf8") as f:
        for r in map(json.loads, f):
            if (
                r["status"] == "ok"
                and "disambiguation" not in r["description"].lower()
                and not {"Q4167410", "Q22808320", "Q13406463"}.intersection(
                    r["properties"].get("P31", [])
                )
            ):
                known_ids.add(r["qid"])
    stats = dict(
        nil=sum(nil.values()),
        only_nil=sum(counts[t] == nil[t] for t in counts),
        qid=len(target) - sum(nil.values()),
        covered=sum(q in known_ids for k, q in truth),
        historical=inventory(ROOT),
    )
    outputs = []
    for stage, folder in [("before", ROOT / "before"), ("after", ROOT)]:
        rows = predictions(folder)
        if rows.keys() != set(target):
            raise ValueError("Missing predictions")
        answers = {k: v["entity_id"] for k, v in rows.items()}
        outputs.append(answers)
        stats[stage], errors = compare(truth, list(answers.items()))
        save(
            ROOT / f"errors_{stage}.csv",
            ["table", "row", "column", "expected", "actual"],
            errors,
        )
        stats[stage]["correct_nil"] = sum(q == answers[k] == "NIL" for k, q in truth)
    a, b = outputs
    raw = {k: v["entity_id"] for k, v in predictions(ROOT / "reviewer").items()}
    if raw.keys() != a.keys():
        raise ValueError("Reviewer coverage")
    stats["reviewer"] = compare(truth, list(raw.items()))[0]
    exact = {k: v["entity_id"] for k, v in predictions(ROOT / "exact").items()}
    stats["exact"] = compare(truth, list(exact.items()))[0]
    dev = set(sorted({k[0] for k in a}, key=lambda t: hashlib.sha256(t.encode()).digest())[:150])
    stats["splits"] = {}
    for name, flag in [("development", True), ("check", False)]:
        subset = [(k, q) for k, q in truth if (k[0] in dev) == flag]
        stats["splits"][name] = {
            stage: compare(subset, [(k, ans[k]) for k, _ in subset])[0]
            for stage, ans in [("before", a), ("reviewer", raw), ("exact", exact), ("after", b)]
        }
    stats["retained"] = sum(exact[k] != raw[k] for k in a)
    per_table = Counter()
    for k, q in truth:
        per_table[k[0]] += int(b[k] == q) - int(a[k] == q)
    stats["table_delta"] = dict(improved=sum(x > 0 for x in per_table.values()),
                                worse=sum(x < 0 for x in per_table.values()),
                                same=sum(x == 0 for x in per_table.values()))
    stats["context_rules"] = dict(Counter(row["reason"] for row in read(ROOT / "conflicts.csv")))
    changes = [
        [*k, a[k], b[k], q, "fixed" if b[k] == q else "regressed"]
        for k, q in truth
        if (a[k] == q) != (b[k] == q)
    ]
    save(
        ROOT / "changes.csv",
        ["table", "row", "column", "before", "after", "gold", "effect"],
        changes,
    )
    stats["fixed"] = sum(r[-1] == "fixed" for r in changes)
    stats["regressed"] = len(changes) - stats["fixed"]
    (ROOT / "metrics.json").write_text(json.dumps(stats, indent=2))
    return stats


def wiki_detail():
    from scripts.secu_wiki_graph import inputs

    with zipfile.ZipFile("data/raw/secu_table/secutable.zip") as z:

        def raw(name):
            return list(
                csv.reader(
                    io.StringIO(
                        z.read("secutable_v2/ground_truth/" + name).decode("utf-8-sig")
                    )
                )
            )

        truth = {
            (t, int(i), int(j)): u.split("/")[-1]
            for t, j, i, u in raw("wikidata/targets/cea_target_gt.csv")
        }
        tables = {t: raw("tables/" + t + ".csv") for t in sorted({k[0] for k in truth})}
    answers = predictions(W)
    old = predictions(W / "before")
    traces = {
        (x["table"], *x["coords"]): x
        for x in map(json.loads, (W / "reviews.jsonl").read_text("utf8").splitlines())
    }
    rows = []
    for t, i, j, v, h, row in inputs():
        k = t, i, j
        original = tables[t][i][j]
        a, b, q = old[k]["entity_id"], answers[k]["entity_id"], truth[k]
        r = traces[k]
        if (r["before"], r["after"], r["value"]) != (a, b, v):
            raise ValueError(k)
        rows.append(
            [
                t,
                i,
                j,
                original,
                v,
                int(original != v),
                int(r["reason"].startswith("review ")),
                a,
                b,
                q,
                int(a == q),
                int(b == q),
            ]
        )
    save(
        W / "cell_audit.csv",
        [
            "table",
            "row",
            "column",
            "raw",
            "cleaned",
            "modified",
            "reviewed",
            "before",
            "after",
            "expected",
            "correct_before",
            "correct_after",
        ],
        rows,
    )
    stats = dict(
        historical=inventory(W),
        modified=sum(r[5] for r in rows),
        reviewed=sum(r[6] for r in rows),
    )
    for label, subset in [
        ("headers", [r for r in rows if not r[1]]),
        ("values", [r for r in rows if r[1]]),
        ("modified_cells", [r for r in rows if r[5]]),
    ]:
        stats[label] = dict(
            n=len(subset),
            before=sum(r[-2] for r in subset),
            after=sum(r[-1] for r in subset),
        )
    (W / "audit.json").write_text(json.dumps(stats, indent=2))


def isolation():
    root = R / "secu_table"

    def col(stage):
        return {
            (r["table"], r["column"]): r["class_id"]
            for r in read(root / stage / "cta.csv")
        }

    def pair(stage):
        return {
            (r["table"], r["target"]): r["property_id"]
            for r in read(root / stage / "cpa.csv")
        }

    a, b = col("before"), col("")
    p, q = pair("before"), pair("")
    keys = sorted(
        {
            (t + ".csv", j)
            for t, i, j, u in json.loads(
                Path("data/ground_truth/secu_table/cpa.json").read_text()
            )
        }
    )
    save(
        root / "isolated_pairs.csv",
        [
            "table",
            "target",
            "primary_class",
            "primary_property",
            "reviewed_class",
            "reviewed_property",
        ],
        ([*k, a.get(k, ""), p.get(k, ""), b.get(k, ""), q.get(k, "")] for k in keys),
    )


def main():
    from scripts.context_audit import main as audit_context

    audit_context()
    wiki_detail()
    isolation()
    previous = json.loads((R / "experiments.json").read_text())
    final = {
        "mammotab_complete": complete(),
        **{k: v for k, v in previous.items() if k.startswith("secu_table")},
        "secu_wiki_cea": json.loads((W / "metrics.json").read_text()),
    }
    (R / "final.json").write_text(json.dumps(final, indent=2))


if __name__ == "__main__":
    main()
