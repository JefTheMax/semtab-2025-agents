"""Per-table annotation plans and row-level reviews using cleaned CWE tables."""

import json
import time
from collections import defaultdict
from pathlib import Path

from rapidfuzz.fuzz import ratio

from scripts.secu_wiki_graph import ROOT, graph, inputs, variants
from scripts.start_model import contextual_settings as settings
from scripts.start_model import running
from src.agents.annotator import Session
from src.agents.contextual import snippet, verify
from src.export import export
from src.llm import Model
from src.offline import local_only
from src.tools.search import Index, norm
from src.tools.sparql import LABEL, WD


def experiment(fresh=True):
    start = time.monotonic()
    idx = Index(graph(), "mammotab")
    hints = defaultdict(set)
    for q, words in json.loads((ROOT / "sources.json").read_text()).items():
        for w in words:
            hints[norm(w)].add(q)
    tables = defaultdict(list)
    for t, i, j, v, h, row in inputs():
        tables[t].append((i, j, v, h, row))

    def candidates(v, context):
        terms = [norm(w) for w in variants(v)[:2] if norm(w)]
        ids = set()
        for term in terms:
            ids.update(idx.names.get(term, ()))
            ids.update(hints[term])

        def score(q):
            name, desc = idx.items[q]
            relevance = sum(
                word in norm(desc)
                for word in (
                    "comput",
                    "attack",
                    "secur",
                    "software",
                    "program",
                    "data",
                    "vulnerab",
                    "information",
                )
            )
            shared = set(norm(context).split()) & set(norm(desc + " " + name).split())
            bonus = sum(1 for w in shared if len(w) > 4)
            return round(
                max(ratio(norm(name), w) for w in terms)
                + 12 * min(3, relevance)
                + 6 * min(bonus, 4)
            )

        return sorted(
            (
                (q, score(q))
                for q in ids
                if q in idx.items and q not in idx.service_pages
            ),
            key=lambda x: (-x[1], x[0]),
        )

    before = []
    after = []
    plans = {}
    with running(settings()):
        s = Session(Model(settings()), "secu_wiki", fresh)
        # Freeze all initial predictions before reviewing any cell.
        work = []
        for t, rows in tables.items():
            table = json.loads(
                Path("data/prepared/secu_table", t + ".json").read_text("utf8")
            )
            headers = table["headers"]
            records = table["rows"]
            fields_of_interest = [
                "CWE-ID",
                "Name",
                "Status",
                "Weakness Abstraction",
                "Description",
                "Extended Description",
            ]
            samples = []
            demos = []
            for pos in (
                sorted({0, len(records) // 2, len(records) - 1}) if records else ()
            ):
                fields = dict(zip(headers, records[pos]))
                samples.append(
                    " | ".join(
                        snippet(fields.get(k, ""), n)
                        for k, n in [("CWE-ID", 12), ("Name", 72), ("Description", 68)]
                    )
                )
                hits = candidates(fields.get("Name", ""), fields.get("Description", ""))
                if hits:
                    demos.append(hits[0][0])
            missing = sum(not cell.strip() for r in records for cell in r)
            question = (
                f"CWE table, {len(records)} rows, {missing} blanks. Fields: "
                + ", ".join(k for k in fields_of_interest if k in headers)
                + ". Choose linking strategy for this table. Samples ID | name | description:\n"
                + "\n".join(samples)
            )

            def probe(action, demos=demos):
                if not demos:
                    return "No local match among sampled names"
                if action == "L":
                    return ", ".join(idx.items[q][0][:60] for q in demos)
                if action == "S":
                    return ", ".join(
                        next(idx.graph.query(f"<{WD + q}> <{LABEL}> ?v"))["v"][:60]
                        for q in demos
                    )
                return str(
                    [(idx.items[q][1][:64], sorted(idx.links[q])[:4]) for q in demos]
                )

            mode = s.loop(
                "annotator",
                question,
                probe,
                lambda: {"E": "exact label", "A": "allow aliases"},
            )
            steps = s.steps[:]
            plans[t] = dict(
                initial=mode,
                steps=steps,
                count=len(rows),
                headers=headers,
                samples=samples,
                missing=missing,
            )
            for i, j, v, h, row in rows:
                fields = dict(zip(headers, row))
                if i:
                    context = " | ".join(
                        k + "=" + snippet(fields[k], limit)
                        for k, limit in [
                            ("CWE-ID", 16),
                            ("Status", 32),
                            ("Weakness Abstraction", 36),
                            ("Description", 265),
                            ("Extended Description", 145),
                        ]
                        if fields.get(k)
                    )
                    context = "Field=" + h + " | " + context
                else:
                    sample_values = [
                        snippet(r[j], 56) for r in records[:2] if j < len(r) and r[j]
                    ]
                    context = (
                        "CWE header; other fields="
                        + ", ".join(x for x in headers if x != h)[:195]
                        + " | examples="
                        + str(sample_values)
                    )
                ranked = candidates(v, context)
                exact = [
                    x
                    for x, score in ranked
                    if norm(idx.items[x][0]) == norm(v)
                    or (mode == "A" and x in idx.names.get(norm(v), ()))
                ]
                a = exact[0] if exact else "NIL"
                before.append([t + ".csv", i, j, a, idx.items.get(a, ("",))[0]])
                work.append(
                    (t, i, j, v, context, ranked, a, steps, fields.get("CWE-ID", ""))
                )
        export(ROOT / "before", "cea", before)
        for t, i, j, v, context, ranked, a, steps, code in work:
            s.table = t
            s.steps = []
            menu = {}
            b = a
            reason = "no candidate" if not ranked else "unambiguous exact"
            if ranked and (len(ranked) > 1 or a == "NIL"):
                b, choice, menu = verify(s, idx, v, context, a, ranked)
                reason = "review " + choice
            after.append([t + ".csv", i, j, b, idx.items.get(b, ("",))[0]])
            s.record(
                "cea",
                [i, j],
                a,
                b,
                reason,
                steps + s.steps,
                candidates=ranked,
                context=context,
                menu=menu,
                value=v,
            )
        export(ROOT, "cea", after)
        (ROOT / "decisions.json").write_text(json.dumps(plans, indent=2))
        stats = s.save()
    stats.update(
        elapsed_seconds=time.monotonic() - start + stats["prior_elapsed"],
        model=settings()["model"],
        device=settings()["accelerator"],
    )
    (ROOT / "usage.json").write_text(json.dumps(stats, indent=2))
    print(stats)


if __name__ == "__main__":
    local_only()
    experiment(False)
