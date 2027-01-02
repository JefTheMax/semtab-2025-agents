"""Сверка уже готовых ответов, включая дополнительный трек Wikidata."""

import csv
import io
import json
import zipfile
from collections import Counter
from pathlib import Path

from scripts.submission import coordinates
from src.export import HEADERS
from src.metrics import compare

R = Path("results")
M = R / "mammotab"
W = R / "secu_wiki"


def read(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def save(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def predictions(path):
    rows = read(path / "cea.csv")
    out = {(Path(r["table"]).stem, int(r["row"]), int(r["column"])): r for r in rows}
    if len(out) != len(rows):
        raise ValueError("Duplicate prediction")
    return out


def mammo():
    targets = coordinates("mammotab", "cea")
    sample = [r["table"] for r in read(Path("data/mammotab_sample.csv"))]
    truth = {
        (t, i, j): q
        for t, i, j, q in json.loads(
            Path("data/ground_truth/mammotab/cea.json").read_text()
        )
    }
    if not truth.keys() <= targets or any(
        q != "NIL" and not q.startswith("Q") for q in truth.values()
    ):
        raise ValueError("Invalid gold")
    counts = Counter(t for t, i, j in targets)
    known = Counter(t for t, i, j in truth)
    nil = Counter(t for (t, i, j), q in truth.items() if q == "NIL")
    if len(sample) != 500 or set(sample) != set(known) or len(known) != 500:
        raise ValueError("Sample without labels")
    save(
        M / "sample_validation.csv",
        ["table", "targets", "known", "qid", "nil", "unknown"],
        (
            [t, counts[t], known[t], known[t] - nil[t], nil[t], counts[t] - known[t]]
            for t in sample
        ),
    )
    answers = []
    for stage, folder in [("before", M / "before"), ("after", M)]:
        rows = predictions(folder)
        if rows.keys() != targets:
            raise ValueError("Targets mismatch")
        save(
            M / "evaluated" / f"cea_{stage}.csv",
            HEADERS["cea"],
            (rows[k].values() for k in sorted(truth)),
        )
        answers.append({k: r["entity_id"] for k, r in rows.items()})
    changes = []
    a, b = answers
    for k, q in truth.items():
        if (a[k] == q) != (b[k] == q):
            changes.append([*k, a[k], b[k], q, "fixed" if q == b[k] else "regressed"])
    save(
        M / "changes.csv",
        ["table", "row", "column", "before", "after", "gold", "effect"],
        changes,
    )


def wiki():
    with zipfile.ZipFile("data/raw/secu_table/secutable.zip") as z:
        f = io.StringIO(
            z.read(
                "secutable_v2/ground_truth/wikidata/targets/cea_target_gt.csv"
            ).decode("utf-8-sig")
        )
        truth = [
            ((t, int(i), int(j)), uri.split("/")[-1]) for t, j, i, uri in csv.reader(f)
        ]
    stats = {}
    errors = []
    for stage, folder in [("before", W / "before"), ("after", W)]:
        rows = predictions(folder)
        if rows.keys() != {k for k, q in truth}:
            raise ValueError("Wikidata coordinates")
        stats[stage], err = compare(
            truth, [(k, r["entity_id"]) for k, r in rows.items()]
        )
        errors.append({tuple(r[:3]) for r in err})
        save(
            W / f"errors_{stage}.csv",
            ["table", "row", "column", "expected", "actual"],
            err,
        )
    a, b = errors
    stats.update(fixed=len(a - b), regressed=len(b - a))
    (W / "metrics.json").write_text(json.dumps(stats, indent=2))
    return Counter(t for t, i, j in rows)


def main():
    mammo()
    wc = wiki()
    rows = []
    for track in ("secu_table", "secu_test"):
        for r in read(R / track / "coverage.csv"):
            rows.append(
                [track, *r.values(), wc[r["table"]] if track == "secu_table" else 0]
            )
    if len({tuple(r[:2]) for r in rows}) != 1554:
        raise ValueError("Secu coverage")
    save(
        R / "secu_table/all_tables_coverage.csv",
        ["subset", *r.keys(), "wikidata_targets"],
        rows,
    )


if __name__ == "__main__":
    main()
