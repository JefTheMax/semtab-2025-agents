"""Создание подаваемых файлов из предсказаний и официальных координат."""

import csv
import json
from pathlib import Path

from src.export import export


def coordinates(track, task):
    targets = set()
    file = "mammotab" if track == "mammotab" else task
    for t, *values in json.loads(Path("data/targets", file + ".json").read_text()):
        point = list(map(int, values))
        if track == "secu_table" and task == "cea":
            point = [point[1] - 1, point[0]]
        targets.add((t, *point))
    return targets


def submit(track, task):
    targets = coordinates(track, task)
    folder = Path("results") / track

    def rows():
        seen = set()
        with (folder / (task + ".csv")).open(encoding="utf8", newline="") as f:
            reader = csv.reader(f)
            next(reader)
            for filename, *coords, uri, label in reader:
                key = (Path(filename).stem, *map(int, coords))
                if key in seen:
                    raise ValueError(key)
                seen.add(key)
                if key in targets:
                    yield [filename, *key[1:], uri, label]

    export(folder / "submission", task, rows())


if __name__ == "__main__":
    submit("mammotab", "cea")
    for task in ["cea", "cta", "cpa"]:
        submit("secu_table", task)
