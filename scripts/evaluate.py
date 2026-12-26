"""Оценка после завершения инференса. Идентификаторы сравниваются строго."""

import csv
import json
from pathlib import Path

from src.export import export
from src.metrics import compare, measures

TRACKS = [
    ("mammotab", "cea"),
    ("secu_table", "cea"),
    ("secu_table", "cta"),
    ("secu_table", "cpa"),
]


def evaluate(track, task, stage="", names=None, submit=False):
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
    targets = {key for key, q in gold}
    folder = Path("results") / track
    answers = []
    selected = []
    with (folder / stage / (task + ".csv")).open(encoding="utf8", newline="") as f:
        reader = csv.reader(f)
        next(reader)
        for filename, *coords, q, label in reader:
            name = Path(filename).stem
            if names is not None and name not in names:
                continue
            key = (name, *map(int, coords))
            answers.append((key, q))
            if key in targets:
                selected.append([filename, *key[1:], q, label])
    if submit:
        export(folder / "submission", task, selected)
    return compare(gold, answers)


def experiment(track, task, names=None):
    initial, miss0 = evaluate(track, task, "before", names)
    final, miss1 = evaluate(track, task, "", names, names is None)
    a, b = [{tuple(row[:-2]) for row in errors} for errors in [miss0, miss1]]
    return dict(
        before=initial,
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


if __name__ == "__main__":
    main()
