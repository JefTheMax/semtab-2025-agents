"""Воспроизводимая статистика голосования, пропусков и экспериментов."""

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path("results")


def read(p):
    return json.loads(p.read_text("utf8"))


def audit(track):
    path = ROOT / track
    calls = read(path / "calls.json")
    usage = read(path / "usage.json")
    assert usage["tokens"] == sum(r["input"] + r["output"] for r in calls.values())
    totals = defaultdict(Counter)
    unique = defaultdict(set)
    for rec in read(path / "decisions.json"):
        for column in rec.get("columns_inferred", {}).values():
            totals["types"][column["topic"]] += 1
    with (path / "reviews.jsonl").open(encoding="utf8") as stream:
        for row in map(json.loads, stream):
            t = row["task"]
            c = totals[t]
            c["examined"] += 1
            if not row["verified"]:
                c["empty_pool"] += 1
                continue
            first = row["steps"][-1]
            other = row["repeat"]
            a, b = calls[first], calls[other]
            assert a["message"].rsplit("\n", 1)[0] == b["message"].rsplit("\n", 1)[0]
            k = row["order"]
            rot = k[1:] + k[:1]
            decoded = [k["ABCD".index(a["action"])], rot["ABCD".index(b["action"])]]
            assert decoded == row["votes"]
            unique[t].add((first, other))
            c["verified"] += 1
            c["stable"] += row["stable"]
            c["first_position"] += a["action"] == "A"
            c["other_position"] += a["action"] != "A"
            c["changed"] += row["before"] != row["after"]
            c["graph_resolved"] += (
                row["reason"] == "unique compatible term with observed graph instances"
            )
            c["adjudication"] += "tie_break" in row
            c["confirmed"] += (
                row.get("tie_break") is not None
                and calls[row["tie_break"]]["action"] == "Y"
            )
            c["stable_alternative"] += row["stable"] and decoded[0] in ("B", "C")
            c["stable_abstain"] += row["stable"] and decoded[0] == "N"
            c["multi_entity"] += len(k) > 2
            if row["stable"] != (decoded[0] == decoded[1]):
                raise ValueError("Duplicate semantic option")
    for t, keys in unique.items():
        totals[t]["unique_questions"] = len(keys)
    totals["tool_choices"] = Counter(
        r["action"] for r in calls.values() if r["action"] in "LSP"
    )
    return totals


def main():
    info = {
        name: audit(name)
        for name in [
            "mammotab",
            "mammotab/blind",
            "secu_table",
            "secu_table/uncleaned",
            "secu_test",
        ]
    }
    with (ROOT / "errors.csv").open(encoding="utf8", newline="") as f:
        mistakes = list(csv.DictReader(f))
    info["mismatches"] = sum(
        r["task"] == "cta"
        and r["expected"].endswith("#AplicablePlatform")
        and r["actual"].endswith("#ApplicablePlatform")
        for r in mistakes
    )
    (ROOT / "audit.json").write_text(
        json.dumps(info, ensure_ascii=False, indent=2), encoding="utf8"
    )


if __name__ == "__main__":
    main()
