"""Контрольные варианты используют те же графы и входные таблицы без модели."""

import json
import time
from collections import defaultdict
from pathlib import Path

from src.agents import schema, secu
from src.export import export
from src.offline import local_only
from src.orchestrator import tables
from src.tasks.cea import column_profile, ranked
from src.tools.search import Index
from src.tools.sparql import LocalGraph


class Ranking:
    rules_only = True
    steps = ()

    def loop(self, role, question, probe, choices):
        options = choices()
        return "E" if "E" in options else next(iter(options))


def control(track):
    clock = time.monotonic()
    folder = Path("results") / track
    graph = LocalGraph("graphs/wikidata" if track == "mammotab" else "graphs/sepses")
    idx = Index(graph, track)
    results = defaultdict(list)
    if track == "secu_table":
        ont = schema.Ontology(graph)
        requests = defaultdict(list)
        for name, col, row in json.loads(Path("data/targets/cea.json").read_text()):
            requests[name].append((int(row) - 1, int(col)))
    else:
        from scripts.submission import coordinates

        targets = coordinates(track, "cea")
    for t in tables(track):
        name = t["name"]
        if track == "secu_table":
            out = defaultdict(list)
            before = defaultdict(list)
            secu.annotate(Ranking(), t, idx, ont, "CWE", requests[name], out, before)
            schema.annotate(Ranking(), ont, t, "CWE", out, before)
            for task, rows in out.items():
                results["rules", task].extend([name + ".csv", *row] for row in rows)
        else:
            profile = column_profile(idx, t["rows"])
            for i, row in enumerate(t["rows"]):
                for j, v in enumerate(row):
                    if (name, i, j) not in targets:
                        continue
                    for mode in ["rules", "isolated"]:
                        context = (
                            " ".join(row[:j] + row[j + 1 :])[:180]
                            if mode == "rules"
                            else ""
                        )
                        pool = ranked(
                            idx,
                            v,
                            context,
                            "O",
                            False,
                            profile.get(j) if mode == "rules" else None,
                        )
                        if not pool and len(v) >= 3 and any(c.isalpha() for c in v):
                            pool = [
                                r
                                for r in ranked(
                                    idx,
                                    v,
                                    context,
                                    "O",
                                    True,
                                    profile.get(j) if mode == "rules" else None,
                                )
                                if r[1] >= 90 or r[2] >= 100
                            ]
                        q = pool[0][0] if pool else "NIL"
                        results[mode, "cea"].append(
                            [name + ".csv", i, j, q, idx.items[q][0] if pool else ""]
                        )
    for (mode, task), rows in results.items():
        export(folder / mode, task, rows)
    (folder / "controls.json").write_text(
        json.dumps(dict(elapsed_seconds=time.monotonic() - clock, calls=0), indent=2)
    )


if __name__ == "__main__":
    local_only()
    control("secu_table")
    control("mammotab")
