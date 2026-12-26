"""Расширение множества кандидатов. Никаких файлов с эталонами."""

import collections
import csv
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from scripts.history import BASE, CACHE, original, query, run


def normalized(v):
    return " ".join(re.findall(r"\w+", v.casefold()))


def ambiguous(row):
    return (
        bool(
            {"Q4167410", "Q22808320", "Q13406463"}
            & set(row.get("properties", {}).get("P31", []))
        )
        or "disambiguation" in row.get("description", "").lower()
    )


def find(item):
    q, label = item
    path = BASE / "search" / (q + ".json")
    if path.exists():
        return json.loads(path.read_text())
    # Поиск даёт только номера кандидатов. Все используемые поля получаются заново из истории.
    response = query(
        action="wbsearchentities", search=label, language="en", type="item", limit=12
    )
    found = []
    for rec in response["search"]:
        if rec.get("id") == q or "disambiguation" in rec.get("description", "").lower():
            continue
        if normalized(rec.get("label", "").split(" (")[0]) == normalized(label):
            found.append(rec["id"])
    path.write_text(json.dumps(found))
    return found


def extend(base):
    (BASE / "search").mkdir(exist_ok=True)
    cnt = collections.Counter()
    for f in sorted(Path("data/prepared/mammotab").glob("*.json")):
        for values in json.loads(f.read_text("utf8"))["rows"]:
            cnt.update(normalized(v) for v in values)
    related = collections.Counter()
    choices = []
    for q in sorted(base):
        r = json.loads((CACHE / (q + ".json")).read_text("utf8"))
        if r["status"] != "ok":
            continue
        if ambiguous(r):
            label = r["label"].split(" (")[0]
            if cnt[normalized(label)] and len(label) >= 3:
                choices.append((q, label))
            continue
        for k, links in r["properties"].items():
            related.update(v for v in links if v.startswith("Q") and v not in base)
    choices.sort(
        key=lambda item: (-cnt[normalized(item[1])], -int(" " in item[1]), item[0])
    )
    choices = choices[:450]
    ids = {q: "initial" for q in base}
    # Классы, занятия, государства и другие часто встречающиеся объекты свойств.
    for q, _ in related.most_common(420):
        ids[q] = "linked"
    with ThreadPoolExecutor(3) as pool:
        for (source, _), qs in zip(choices, pool.map(find, choices)):
            for q in qs[:3]:
                ids.setdefault(q, "alternative:" + source)
    dest = Path("results/history")
    dest.mkdir(exist_ok=True, parents=True)
    with (dest / "candidates.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(["qid", "origin"])
        w.writerows(sorted(ids.items()))
    return ids


if __name__ == "__main__":
    base = original()
    if not base:
        raise RuntimeError("Run scripts.wiki or use the published candidate list")
    run(base)
    ids = extend(base)
    print(collections.Counter(s.split(":")[0] for s in ids.values()), flush=True)
    run(ids)
