"""Оркестратор не читает эталонных ответов. Публикуются полные и первичные аннотации."""

import csv
import json
import time
from collections import Counter, defaultdict
from pathlib import Path

from src.agents import schema, secu
from src.agents.annotator import Session
from src.export import export
from src.preprocessing import clean_record, spelling_dictionary
from src.tasks.cve import CVEIndex
from src.tools.search import Index
from src.tools.sparql import LocalGraph


def tables(track, raw=False):
    if track == "secu_test":
        from scripts.secu_test import inputs

        yield from inputs()
        return
    folder = Path("data/prepared")
    if track == "mammotab":
        with open("data/mammotab_sample.csv") as fp:
            paths = [
                folder / "population" / (row["table"] + ".json")
                for row in csv.DictReader(fp)
            ]
    else:
        paths = sorted((folder / ("raw_secu" if raw else track)).glob("*.json"))
    for p in paths:
        yield json.loads(p.read_text("utf8"))


def annotate(model, track, fresh=True, raw=False, isolated=False):
    start = time.monotonic()
    session = Session(
        model,
        "mammotab/blind" if isolated else track if not raw else "secu_table/uncleaned",
        fresh,
    )
    graph = LocalGraph(
        model.cfg["graphs"]["wikidata" if track == "mammotab" else "sepses"]
    )
    index = Index(graph, track)
    targets = defaultdict(list)
    if track == "mammotab":
        from scripts.submission import coordinates

        targets = defaultdict(set)
        for name, i, j in coordinates(track, "cea"):
            targets[name].add((i, j))
    else:
        ontology = schema.Ontology(graph)
        if track == "secu_test":
            cve = CVEIndex(LocalGraph("graphs/sepses/cve"))
            dictionary = spelling_dictionary()
        else:
            for name, col, row in json.loads(Path("data/targets/cea.json").read_text()):
                targets[name].append((int(row) - 1, int(col)))
    counts = (
        json.loads(Path("results/secu_table/cleaned.json").read_text())
        if track == "secu_table" and not raw
        else {}
    )
    cleaning = Counter()
    logs = []
    tasks = ["cea"] if track == "mammotab" else ["cea", "cta", "cpa"]
    result = {task: [] for task in tasks}
    initial = {task: [] for task in tasks}
    for t in tables(track, raw):
        name = session.table = t["name"]
        pos = len(session.trace)
        before = defaultdict(list)
        out = defaultdict(list)
        cleaned = counts.get(name, 0)
        if track == "mammotab":
            from src.agents.mammo import annotate_cells

            plan = annotate_cells(
                session, index, t, out, before, isolated, targets[name]
            )
            family = "Wikidata"
        else:
            family = (
                "CVE"
                if "Votes" in t["headers"]
                or any(r and r[0].startswith("CVE-") for r in t["rows"][:5])
                else "CWE"
            )
            if track == "secu_test":
                detail = clean_record(t, dictionary)
                from src.preprocessing import record_changes

                cleaned = record_changes("secu_test", t, t.pop("original"))
                cleaning.update(detail)
            coords = (
                targets[name]
                if track == "secu_table"
                else enumerate([0] * len(t["rows"]))
            )
            plan = secu.annotate(
                session,
                t,
                cve if family == "CVE" else index,
                ontology,
                family,
                coords,
                out,
                before,
            )
            if track == "secu_table":
                # The baseline sees only primary CEA and propagates its own CTA.
                schema.annotate(
                    session, ontology, t, family, before, None, initial_only=True
                )
            schema.annotate(session, ontology, t, family, out, defaultdict(list))
        for task in tasks:
            result[task].extend([name + ".csv", *r] for r in out[task])
            if track != "secu_test":
                initial[task].extend([name + ".csv", *r] for r in before[task])
        changes = Counter(
            r["task"] for r in session.trace[pos:] if r["before"] != r["after"]
        )
        logs.append(
            dict(
                table=name,
                plan=plan,
                columns_inferred=getattr(session, "column_plans", {}),
                cleaned=cleaned,
                family=family,
                rows=len(t["rows"]),
                columns=len(t["headers"]),
                corrections=sum(changes.values()),
                by_task=changes,
                **{k: len(out[k]) for k in tasks},
            )
        )
        if len(logs) % 25 == 0 or len(logs) < 3:
            print(
                track,
                len(logs),
                "queries",
                len(session.calls),
                "seconds",
                round(time.monotonic() - start, 2),
                flush=True,
            )
    assert len(logs) == {"mammotab": 500, "secu_table": 76, "secu_test": 1478}[track]
    for task in tasks:
        export(session.folder, task, result[task])
        if track != "secu_test":
            export(session.folder / "before", task, initial[task])
    (session.folder / "decisions.json").write_text(json.dumps(logs, indent=1))
    if cleaning:
        (session.folder / "preprocessing.json").write_text(
            json.dumps(cleaning, indent=2)
        )
    stats = session.save()
    stats.update(
        model=model.cfg["model"],
        tables=len(logs),
        corrections=sum(r["corrections"] for r in logs),
        elapsed_seconds=time.monotonic() - start + stats["prior_elapsed"],
    )
    (session.folder / "usage.json").write_text(json.dumps(stats, indent=2))
    return stats
