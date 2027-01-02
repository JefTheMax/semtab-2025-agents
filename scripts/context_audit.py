"""Verify actual prompts and the correspondence between decisions and exports."""

import json
from collections import Counter

from scripts.complete_sample import ROOT
from scripts.guard import conflict, index, resolve
from scripts.validation import R, W, predictions
from src.agents.contextual import snippet


def inspect(folder):
    calls = json.loads((folder / "calls.json").read_text("utf8"))
    plans = json.loads((folder / "decisions.json").read_text("utf8"))
    primary = predictions(folder / "before")
    final = predictions(folder)
    raw = predictions(folder / "reviewer") if folder == ROOT else final
    if folder == ROOT:
        idx = index()
        exact = predictions(folder / "exact")
        if exact.keys() != primary.keys():
            raise ValueError("Exact stage coverage")
    sequences = set()
    decisions = Counter()
    counts = Counter()
    roles = Counter(x["role"] for x in calls.values())
    for name, p in plans.items():
        if folder == W:
            steps = p["steps"]
            first = calls[steps[0]]["message"]
            if str(p["missing"]) + " blanks" not in first or not all(
                v in first for v in p["samples"]
            ):
                raise ValueError(("Missing examples", name))
            sequences.add(tuple(steps))
        else:
            for col, (_, steps, _) in p.items():
                first = calls[steps[0]]["message"]
                if "Target values and neighbors:" not in first:
                    raise ValueError((name, col))
                sequences.add(tuple(steps))
    seen = set()
    with (folder / "reviews.jsonl").open(encoding="utf8") as f:
        for r in map(json.loads, f):
            k = (r["table"], *r["coords"])
            if folder == ROOT:
                mid = resolve(r["before"], r["after"], r["candidates"])
                expected = "NIL" if conflict(r, mid, plans, idx) else mid
                if mid != exact[k]["entity_id"] or expected != final[k]["entity_id"]:
                    raise ValueError(("Context mismatch", k))
            if (
                k in seen
                or r["before"] != primary[k]["entity_id"]
                or r["after"] != raw[k]["entity_id"]
            ):
                raise ValueError(("Mismatch", k))
            seen.add(k)
            if not r["menu"]:
                if r["before"] != r["after"]:
                    raise ValueError(("Changed without review", k))
                continue
            call = calls[r["steps"][-1]]
            msg = call["message"]
            keep = next((key for key, v in r["menu"].items() if v == r["before"]), None)
            counts["kept"] += int(r["before"] == r["after"])
            if (
                call["role"] != "reviewer"
                or keep is None
                or r["menu"][call["action"]] != r["after"]
            ):
                raise ValueError(("Invalid decision", k))
            if not all(
                word in msg
                for word in [
                    f"Initial: {keep} (keep initial)",
                    "Initial: ",
                    "Cell: " + snippet(r["value"], 140),
                    r["context"],
                ]
            ):
                raise ValueError(("Missing context", k))
            counts["reviewed"] += 1
            decisions[call["action"]] += 1
            if r["before"] != "NIL" and r["before"] not in [
                c[0] for c in r["candidates"][:2]
            ]:
                counts["initial_outside_top_two"] += 1
                counts["kept_outside_top_two"] += int(r["after"] == r["before"])
    if seen != set(primary) or seen != set(final) or seen != set(raw):
        raise ValueError("Incomplete trace")
    return dict(
        tables=len(plans),
        positions=len(seen),
        unique_plans=len(sequences),
        calls=roles,
        decisions=decisions,
        **counts,
    )


def main():
    summary = {p.name: inspect(p) for p in [W, ROOT]}
    (R / "context_audit.json").write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
