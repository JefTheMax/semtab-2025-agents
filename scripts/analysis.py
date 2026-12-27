"""Анализ охвата. Эталоны читаются только после экспорта ответов."""

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from src.metrics import measures


def read(path):
    return json.loads(Path(path).read_text("utf8"))


def coverage():
    out = Path("results/secu_test")
    if not (out / "decisions.json").exists():
        return {}
    logs = read(out / "decisions.json")
    annotated = defaultdict(set)
    with (out / "cea.csv").open(encoding="utf8", newline="") as fp:
        for r in csv.DictReader(fp):
            annotated[Path(r["table"]).stem].add(int(r["row"]))
    # Отсутствие совпадения отделено от NIL, используемого в MammoTab.
    gaps = {}
    for item in logs:
        name = item["table"]
        missing = sorted(set(range(item["rows"])) - annotated[name])
        if missing:
            gaps[name] = missing
    (out / "unlinked_rows.json").write_text(json.dumps(gaps, separators=(",", ":")))
    return dict(
        tables=len(logs),
        rows=sum(t["rows"] for t in logs),
        unlinked=sum(map(len, gaps.values())),
        no_matches=[t["table"] for t in logs if not t["cea"]],
        no_pairs=[t["table"] for t in logs if t["columns"] == 1],
        preprocessing_changes=sum(t.get("cleaned", 0) for t in logs),
        **{task: sum(t[task] for t in logs) for task in ("cea", "cta", "cpa")},
    )


def analyze():
    base = Path("results")
    gold = read("data/ground_truth/mammotab/cea.json")
    with (base / "mammotab/cea.csv").open(encoding="utf8", newline="") as f:
        answers = {
            (Path(row["table"]).stem, int(row["row"]), int(row["column"])): row[
                "entity_id"
            ]
            for row in csv.DictReader(f)
        }
    total = Counter()
    hits = Counter()
    nils = Counter()
    errors = Counter()
    good = set()
    if (base / "history/revisions.csv").exists():
        with (base / "history/revisions.csv").open(encoding="utf8") as f:
            good = {
                r["qid"]
                for r in csv.DictReader(f)
                if r["status"] == "ok" and not int(r["disambiguation"])
            }
    misses = Counter()
    for name, i, j, expected in gold:
        actual = answers[name, i, j]
        total[name] += 1
        hits[name] += expected == actual
        nils[name] += expected == "NIL"
        if expected != actual:
            if actual == "NIL":
                misses["outside_index" if expected not in good else "in_index"] += 1
            errors[
                "false_link"
                if expected == "NIL"
                else "false_nil"
                if actual == "NIL"
                else "wrong_entity"
            ] += 1
    largest = max(nils, key=nils.get)
    rest = sum(total.values()) - total[largest]
    extra = coverage()
    if good and set(answers.values()) - good - {"NIL"}:
        raise ValueError("Answer not present in the dated candidate index")
    out = dict(
        secu_test=extra,
        mammotab=dict(
            errors=errors,
            false_nil_detail=misses,
            largest=largest,
            largest_nils=nils[largest],
            largest_targets=total[largest],
            other_tables=measures(sum(hits.values()) - hits[largest], rest, rest),
            macro_accuracy=sum(hits[t] / total[t] for t in total) / len(total),
            eligible_qid_targets=sum(q in good for *_, q in gold),
            qid_targets=sum(q != "NIL" for *_, q in gold),
        ),
    )
    (base / "analysis.json").write_text(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    print(analyze())
