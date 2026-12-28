"""Оценка после завершения инференса. Идентификаторы сравниваются строго."""

import csv
import json
from pathlib import Path

from scripts.submission import coordinates
from src.metrics import compare, measures

TRACKS = [
    ("mammotab", "cea"),
    ("secu_table", "cea"),
    ("secu_table", "cta"),
    ("secu_table", "cpa"),
]


def evaluate(track, task, stage="", names=None):
    gold = []
    for name, *coords, q in json.loads(
        Path(f"data/ground_truth/{track}/{task}.json").read_text()
    ):
        if names is not None and name not in names:
            continue
        coords = list(map(int, coords))
        if track == "secu_table" and task == "cea":
            coords = [coords[1] - 1, coords[0]]
        gold.append(((name, *coords), q))
    targets = coordinates(track, task)
    if {k for k, q in gold} - targets:
        raise ValueError("Missing official targets")
    folder = Path("results") / track
    answers = []
    with (folder / stage / (task + ".csv")).open(encoding="utf8", newline="") as f:
        reader = csv.reader(f)
        next(reader)
        for filename, *coords, q, label in reader:
            name = Path(filename).stem
            if names is not None and name not in names:
                continue
            key = (name, *map(int, coords))
            answers.append((key, q))
    return compare(gold, answers)


def experiment(track, task, names=None):
    initial, miss0 = evaluate(track, task, "before", names)
    final, miss1 = evaluate(track, task, "", names)
    submitted, _ = evaluate(track, task, "submission", names)
    assert all(
        submitted[k] == final[k] for k in ["correct", "targets", "submitted", "f1"]
    )
    controls = {
        mode: evaluate(track, task, mode, names)[0]
        for mode in (
            ["rules", "isolated", "blind"]
            if track == "mammotab"
            else ["rules", "uncleaned"]
        )
    }
    a, b = [{tuple(row[:-2]) for row in errors} for errors in [miss0, miss1]]
    return dict(
        before=initial,
        controls=controls,
        official_coordinates=submitted["predictions"],
        including_unknown=measures(
            final["correct"], submitted["predictions"], final["targets"]
        ),
        after=final,
        fixed=len(a - b),
        regressed=len(b - a),
        all_rows=measures(final["correct"], final["predictions"], final["targets"]),
    ), miss1


def main():
    with open("data/mammotab_sample.csv") as f:
        split = {r["table"]: r["split"] for r in csv.DictReader(f)}
    experiments = {}
    summary = {}
    with open("results/errors.csv", "w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(["track", "task", "table", "index1", "index2", "expected", "actual"])
        for track, task in TRACKS:
            key = track + "_" + task
            row, errors = experiment(track, task)
            summary[key] = row["after"]
            experiments[key] = row
            for name, *coords, expected, actual in errors:
                w.writerow(
                    [
                        track,
                        task,
                        name,
                        *coords,
                        *([""] if task == "cta" else []),
                        expected,
                        actual,
                    ]
                )
    for part in ["development", "holdout"]:
        names = {k for k, v in split.items() if v == part}
        experiments[part] = experiment("mammotab", "cea", names)[0]
    Path("results/experiments.json").write_text(json.dumps(experiments, indent=2))
    Path("results/metrics.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    from scripts.analysis import analyze

    analyze()
    from scripts.audit import main as audit

    audit()
    from scripts.diagnostics import main as diagnostics

    diagnostics()
    from scripts.independent import evaluate as independent
    from scripts.reconcile import main as reconcile

    reconcile()
    independent()
    from scripts.robustness import main as robustness

    robustness()


if __name__ == "__main__":
    main()
