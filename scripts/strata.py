"""Фиксированная выборка. Используются только агрегаты разметки, без идентификаторов сущностей."""

import bisect
import csv
import json
import random
import statistics
from pathlib import Path


def select(seed):
    meta = json.loads(Path("data/strata.json").read_text())
    with open("data/pilot_sample.csv") as f:
        seen = {r["table"] for r in csv.DictReader(f)}
    rng = random.Random(seed)
    result = {}
    info = {}
    for split, n in [("development", 32), ("holdout", 18)]:
        groups = [[] for _ in range(10)]
        for name, (offset, rows, cols, known, nil, size) in sorted(meta.items()):
            if (name in seen) == (split == "development"):
                groups[
                    bisect.bisect(
                        [202, 289, 384, 489, 626, 827, 1132, 1683, 3014], size
                    )
                ].append(name)
        for i in range(20000):
            keys = [k for group in groups for k in rng.sample(group, n)]
            _, rows, cols, known, nil, sizes = zip(*(meta[k] for k in keys))
            share = sum(nil) / sum(known)
            largest = max(known) / sum(known)
            if (
                abs(share - 0.1841) < 0.01
                and largest < 0.15
                and abs(statistics.median(rows) - 12) <= 2
                and statistics.median(cols) == 4
                and abs(statistics.mean(sizes) / 1635.61 - 1) < 0.25
            ):
                break
        else:
            raise ValueError((split, share, largest))
        info[split] = dict(
            draw=i + 1,
            tables=len(keys),
            known=sum(known),
            nil=sum(nil),
            share=share,
            largest=largest,
            median_rows=statistics.median(rows),
            median_columns=statistics.median(cols),
            mean_size=statistics.mean(sizes),
        )
        result.update(dict.fromkeys(keys, split))
    print(info)
    Path("results/splits.json").write_text(json.dumps(info, indent=2))
    return result
