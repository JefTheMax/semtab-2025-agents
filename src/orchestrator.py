import hashlib
import json
import time
from collections import defaultdict
from pathlib import Path

from src.agents.annotator import plan
from src.agents.reviewer import audit, resolve_weakness, revise
from src.export import export
from src.tasks.cea import column_profile, rank, weakness
from src.tasks.cpa import relation
from src.tasks.cta import classify
from src.tools.search import Index
from src.tools.sparql import LocalGraph
from src.usage import summarize


def tables(track):
    for path in sorted((Path("data/prepared") / track).glob("*.json")):
        yield json.loads(path.read_text("utf8"))


def plans(model, track):
    folder = Path("results/cache") / track
    folder.mkdir(parents=True, exist_ok=True)
    for table in tables(track):
        dest = folder / (table["name"] + ".json")
        if dest.exists():
            continue
        result = plan(model, table)
        dest.write_text(json.dumps(result), encoding="utf8")
        print(track, table["name"], result["action"], flush=True)


def annotate(model, track):
    start = time.monotonic()
    index = Index(
        LocalGraph(
            model.cfg["graphs"]["wikidata" if track == "mammotab" else "sepses"]
        ),
        track,
    )
    output = defaultdict(list)
    usage = []
    log = []
    targets = defaultdict(list)
    if track == "secu_table":
        for name, col, row in json.loads(Path("data/targets/cea.json").read_text()):
            targets[name].append((int(row) - 1, int(col)))
    for table in tables(track):
        name = table["name"]
        folder = Path("results/cache") / track
        decision = json.loads((folder / (name + ".json")).read_text())
        usage.append(decision)
        tool = decision["action"]
        rows, headers = table["rows"], table["headers"]
        file = name + ".csv"
        items = []
        sample = None
        if track == "secu_table":
            for i, j in targets[name]:
                row = rows[i]
                first, match, code = weakness(index, headers, row, tool)
                items.append((i, j, first, match, code))
                if first and (not sample or (match and match != code)):
                    sample = (" | ".join(row)[:110], first)
            for j, h in enumerate(headers):
                cls = classify(h, index)
                if cls[0]:
                    output["cta"].append([file, j, *cls])
                if j:
                    rel = relation(h, index)
                    if rel[0]:
                        output["cpa"].append([file, 0, j, *rel])
        else:
            profile = column_profile(index, rows)
            for i, row in enumerate(rows):
                for j, text in enumerate(row):
                    context = " ".join(row[:j] + row[j + 1 :])[:180]
                    first = rank(index, text, context, tool, classes=profile.get(j))
                    items.append((i, j, text, context, first))
                    if first[0] != "NIL" and not sample:
                        sample = (" | ".join(row), first[0])
        review_file = folder / (name + ".review.json")
        # Если изменился кандидат, пересмотр старого решения обязателен.
        evidence = [sample, index.items[sample[1]]] if sample else rows[0]
        provenance = json.dumps(
            [model.cfg, model.prompts["reviewer"], evidence], sort_keys=True
        )
        signature = hashlib.sha256(provenance.encode()).hexdigest()
        review = json.loads(review_file.read_text()) if review_file.exists() else {}
        if review.get("signature") != signature:
            review = (
                audit(model, index, sample)
                if sample
                else model.choose(
                    "reviewer", "No exact link. Row: " + " | ".join(rows[0])[:120], "AR"
                )
            )
            review["signature"] = signature
            review_file.write_text(json.dumps(review))
        usage.append(review)
        mode = review["action"]
        changed = 0
        for i, j, a, b, c in items:
            if track == "mammotab":
                q, label = revise(index, a, b, tool, c, mode, profile.get(j))
                changed += q != c[0]
            else:
                q = resolve_weakness(a, b, c, mode)
                changed += q != a
                if not q:
                    continue
                label = q.split("/")[-1] + " applicable platform"
            output["cea"].append([file, i, j, q, label])
        log.append(dict(table=name, tool=tool, review=mode, corrections=changed))
        print(name, tool, mode, changed, flush=True)
    for task, records in output.items():
        export(Path("results") / track, task, records)
    summary = summarize(usage)
    summary.update(
        model=model.cfg["model"],
        tables=len(log),
        corrections=sum(x["corrections"] for x in log),
        stage_seconds=time.monotonic() - start,
    )
    Path(f"results/{track}/decisions.json").write_text(json.dumps(log, indent=2))
    return summary
