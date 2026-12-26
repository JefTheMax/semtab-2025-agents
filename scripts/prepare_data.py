"""Разделение данных. Агентам доступны только подготовленные строки."""

import csv
import io
import json
import sys
import zipfile
from pathlib import Path

import yaml

from scripts.download import records, windows
from scripts.strata import select
from src.preprocessing import fix_spelling, prepare, spelling_dictionary

csv.field_size_limit(10000000)


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf8")


def mammotab(cfg):
    seed = cfg["seed"]
    pool = {}
    for start in windows(seed):
        for name, body in records(start):
            pool[name] = (start, body)
    # Проверка признаков отбора относительно локальных фрагментов до жеребьёвки.
    meta = json.loads(Path("data/strata.json").read_text())
    if pool.keys() != meta.keys():
        raise ValueError("Pool mismatch")
    for name, (offset, body) in pool.items():
        obj = json.loads(body)
        skip = len(obj["header"])
        text = obj["text"][skip:]
        labels = [q for row in obj["entity"][skip:] for q in row if q]
        if [offset, len(text), len(text[0]), len(labels), labels.count("NIL")] != meta[
            name
        ][:5]:
            raise ValueError(name)
    keys = select(seed)
    assert len(keys) == cfg["sample_size"]
    gt = []
    with open("data/mammotab_sample.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["table", "offset", "rows", "columns", "split"])
        for name in keys:
            start, body = pool[name]
            item = json.loads(body)
            skip = len(item["header"])
            rows = item["text"][skip:]
            cols = len(rows[0])
            w.writerow([name, start, len(rows), cols, keys[name]])
            save(
                Path("data/prepared/stratified") / (name + ".json"),
                prepare(name, ["col" + str(i) for i in range(cols)], rows),
            )
            for i, row in enumerate(item["entity"][skip:]):
                for j, q in enumerate(row):
                    if q:
                        gt.append([name, i, j, q])
    print("MammoTab", len(pool), len(keys), len(gt))
    save(Path("data/ground_truth/mammotab/cea.json"), gt)


def secu():
    dictionary = spelling_dictionary()
    changes = {}
    with zipfile.ZipFile("data/raw/secu_table/secutable.zip") as z:

        def read(n):
            with z.open(n) as f:
                return list(csv.reader(io.TextIOWrapper(f, encoding="utf-8-sig")))

        for n in z.namelist():
            if "/ground_truth/tables/" in n and n.endswith(".csv"):
                rows = read(n)
                name = Path(n).stem
                table = prepare(name, rows[0], rows[1:], True)
                changes[name] = fix_spelling(table, dictionary)
                save(
                    Path("data/prepared/secu_table") / (name + ".json"),
                    table,
                )
        save(Path("results/secu_table/cleaned.json"), changes)
        for task in ("cea", "cta", "cpa"):
            prefix = "secutable_v2/ground_truth/sepses/"
            filename = task + "_target_gt.csv"
            gold = read(prefix + "targets/" + filename)
            target = read(prefix + filename)
            assert all(len(r) == (2 if task == "cta" else 3) for r in target)
            save(Path("data/ground_truth/secu_table") / (task + ".json"), gold)
            save(Path("data/targets") / (task + ".json"), target)


if __name__ == "__main__":
    cfg = yaml.safe_load(Path("config/settings.yaml").read_text())
    if "secu" not in sys.argv:
        mammotab(cfg)
    if "mammo" not in sys.argv:
        secu()
