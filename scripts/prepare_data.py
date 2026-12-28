"""Разделение данных. Агентам доступны только подготовленные строки."""

import csv
import io
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

import yaml

from src.preprocessing import clean_record, prepare, record_changes, spelling_dictionary

csv.field_size_limit(10000000)


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf8")


def mammotab(cfg):
    import shutil
    import statistics

    from scripts.corpus_index import check_sample
    from scripts.population import DEST, MANIFEST, download

    download()
    with MANIFEST.open() as f:
        sample = list(csv.DictReader(f))
    assert len(sample) == cfg["sample_size"]
    shutil.copyfile(MANIFEST, "data/mammotab_sample.csv")
    check_sample()
    splits = {}
    labels = json.loads(Path("data/ground_truth/mammotab/cea.json").read_text())
    for split in ["development", "holdout"]:
        group = {r["table"] for r in sample if r["split"] == split}
        tables = [json.loads((DEST / (k + ".json")).read_text("utf8")) for k in group]
        subset = [q for t, i, j, q in labels if t in group]
        splits[split] = dict(
            tables=len(group),
            known=len(subset),
            nil=subset.count("NIL"),
            median_rows=statistics.median(len(t["rows"]) for t in tables),
            median_columns=statistics.median(len(t["headers"]) for t in tables),
        )
    save(Path("results/splits.json"), splits)


def secu():
    dictionary = spelling_dictionary()
    changes = {}
    totals = Counter()
    with zipfile.ZipFile("data/raw/secu_table/secutable.zip") as z:

        def read(n):
            with z.open(n) as f:
                return list(csv.reader(io.TextIOWrapper(f, encoding="utf-8-sig")))

        for n in z.namelist():
            if "/ground_truth/tables/" in n and n.endswith(".csv"):
                rows = read(n)
                name = Path(n).stem
                table = prepare(name, rows[0], rows[1:], True)
                save(
                    Path("data/prepared/raw_secu") / (name + ".json"),
                    dict(name=name, headers=rows[0], rows=rows[1:]),
                )
                detail = clean_record(table, dictionary)
                changes[name] = record_changes("secu_table", table, rows[1:])
                totals.update(detail)
                save(
                    Path("data/prepared/secu_table") / (name + ".json"),
                    table,
                )
        from scripts.secu_test import inputs

        for t in inputs():
            clean_record(t, dictionary)
            record_changes("secu_test", t, t.pop("original"))
        save(Path("results/secu_table/cleaned.json"), changes)
        save(Path("results/secu_table/preprocessing.json"), totals)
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
