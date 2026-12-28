"""Локальные диагностические расчёты только после завершения аннотирования."""

import csv
import json
import random
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from scripts.cve_index import SUBJECT, VOCAB
from scripts.diagnostics import R, answers, load
from scripts.taxonomy import BASE
from src.metrics import compare
from src.tools.sparql import CWE


def local_check():
    # Ручное чтение первой строки 10 таблиц, seed 817, из исходного ZIP.
    # Один неразборчивый ключ не оценивается. Схема CVE задаёт References.
    keys = {
        "table1236": "2022-32224",
        "table1465": "2023-25433",
        "table157": "1999-0001",
        "table197": "2018-1364",
        "table247": "2018-18783",
        "table729": "2020-28273",
        "table782": "2020-5742",
        "table885": "2021-24617",
    }
    ids = set(Path("graphs/sepses/cve/ids.txt").read_text().split())
    assert all("CVE-" + v in ids for v in keys.values())
    gold = defaultdict(list)
    for t, v in keys.items():
        gold["cea"].append(((t, 0, 0), SUBJECT + "CVE-" + v))
    gold["cea"].append((("table135", 0, 0), BASE + "applicablePlatform/CWE-551"))
    for t in [*keys, "table750"]:
        gold["cta"].extend([((t, 0), VOCAB + "CVE"), ((t, 3), VOCAB + "Reference")])
        gold["cpa"].append(((t, 0, 3), VOCAB + "hasReference"))
    gold["cta"].append((("table135", 0), CWE + "CWE"))
    scores = {}
    for task, rows in gold.items():
        test = dict(answers("secu_test", task))
        scores[task] = compare(rows, [(k, test[k]) for k, q in rows if k in test])[0]
    (R / "manual_reference.json").write_text(json.dumps(gold, indent=2))
    return scores


def profile():
    pred = dict(answers("mammotab", "cea"))
    counts = defaultdict(Counter)
    for t, i, j, q in load("data/ground_truth/mammotab/cea.json"):
        counts[t]["n"] += 1
        counts[t]["hits"] += pred[t, i, j] == q
        counts[t]["nil"] += q == "NIL"
    plans = load(R / "mammotab/decisions.json")
    by = {p["table"]: p for p in plans}
    groups = defaultdict(list)
    themes = defaultdict(Counter)
    with open("data/population.csv") as f:
        for row in csv.DictReader(f):
            t = row["table"]
            groups[row["decile"]].append((counts[t]["hits"], counts[t]["n"]))
            themes[row["decile"]].update(
                v["topic"] for v in by[t]["columns_inferred"].values()
            )
    rng = random.Random(817)
    samples = []
    for _ in range(2000):
        hits, total = map(
            sum, zip(*(v for g in groups.values() for v in rng.choices(g, k=len(g))))
        )
        samples.append(hits / total)
    samples.sort()
    return dict(
        interval=[samples[49], samples[1949]],
        replicates=len(samples),
        themes=themes,
        macro=statistics.mean(c["hits"] / c["n"] for c in counts.values() if c["n"]),
        rows=statistics.quantiles([p["rows"] for p in plans], n=4),
        columns=statistics.quantiles([p["columns"] for p in plans], n=4),
    )


def main():
    info = dict(manual=local_check(), sample=profile())
    ledgers = {}
    for folder in (
        "secu_table",
        "secu_table/uncleaned",
        "secu_test",
        "mammotab",
        "mammotab/blind",
        "external",
    ):
        root = R / folder
        usage = load(root / "usage.json")
        with (root / "ledger.jsonl").open() as f:
            events = list(map(json.loads, f))
        done = [r["result"] for r in events if r["event"] == "call"]
        assert events[-1]["event"] == "complete"
        assert sum(r["input"] + r["output"] for r in done) == usage["tokens"]
        assert len(done) == usage["calls"] + usage["cache_hits"]
        ledgers[folder] = dict(
            tokens=usage["tokens"],
            cached_tokens=usage["cached_tokens"],
            attempts=sum(r["event"] == "start" for r in events),
            elapsed=usage["elapsed_seconds"],
            calls=usage["calls"],
            cached=usage["cache_hits"],
        )
    info["cost"] = ledgers
    (R / "robustness.json").write_text(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
