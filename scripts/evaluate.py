import csv
import json
from pathlib import Path

from src.metrics import compare


def evaluate(track, task):
    gold = []
    for name, *coords, q in json.loads(
        Path(f"data/ground_truth/{track}/{task}.json").read_text()
    ):
        coords = list(map(int, coords))
        if track == "secu_table" and task == "cea":
            coords = [coords[1] - 1, coords[0]]
        gold.append(((name, *coords), q))
    with open(f"results/{track}/{task}.csv", encoding="utf8", newline="") as f:
        rows = csv.reader(f)
        next(rows)
        answers = [
            ((Path(name).stem, *map(int, coords)), q)
            for name, *coords, q, label in rows
        ]
    return compare(gold, answers)


def main():
    summary = {}
    with open("results/errors.csv", "w", newline="", encoding="utf8") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["track", "task", "table", "index1", "index2", "expected", "actual"]
        )
        for track, task in [
            ("mammotab", "cea"),
            ("secu_table", "cea"),
            ("secu_table", "cta"),
            ("secu_table", "cpa"),
        ]:
            result, errors = evaluate(track, task)
            summary[track + "_" + task] = result
            for name, *coords, expected, actual in errors:
                writer.writerow(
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
    Path("results/metrics.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    from scripts.analysis import analyze

    analyze()


if __name__ == "__main__":
    main()
