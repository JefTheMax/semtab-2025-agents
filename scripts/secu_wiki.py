"""Per-table annotation plans and row-level reviews using cleaned CWE tables."""

import json
import time
from collections import defaultdict
from pathlib import Path

from rapidfuzz.fuzz import ratio

from scripts.secu_wiki_graph import ROOT, graph, inputs, variants
from scripts.start_model import running, settings
from src.agents.annotator import Session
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
    with running():
        s = Session(Model(settings()), "secu_wiki", fresh)
        # Freeze all initial predictions before reviewing any cell.
        work = []
        for t, rows in tables.items():
            headers = json.loads(
                Path("data/prepared/secu_table", t + ".json").read_text("utf8")
            )["headers"]
            fieldset = [
                x
                for x in headers
                if x
                in (
                    "CWE-ID",
                    "Name",
                    "Status",
                    "Description",
                    "Weakness Abstraction",
                    "Related Attack Patterns",
                )
            ]
            question = (
                f"CWE security table with {len(headers)} fields: "
                + ", ".join(fieldset)
                + ". Link headers and weaknesses."
            )
            demo = candidates(headers[0], "security")

            def probe(a, demo=demo):
                if not demo:
                    return "no match"
                q = demo[0][0]
                if a == "L":
                    return str([idx.items[x][0] for x, _ in demo[:3]])[:110]
                if a == "S":
                    return str(next(idx.graph.query(f"<{WD + q}> <{LABEL}> ?v"), None))
                return str(idx.items[q]) + str(sorted(idx.links[q])[:6])

            mode = s.loop(
                "annotator",
                question,
                probe,
                lambda: {"E": "exact label", "A": "allow aliases"},
            )
            steps = s.steps[:]
            plans[t] = dict(initial=mode, steps=steps, count=len(rows), headers=headers)
            for i, j, v, h, row in rows:
                fields = dict(zip(headers, row))
                context = (
                    " ".join(
                        fields.get(k, "")[:180]
                        for k in (
                            "CWE-ID",
                            "Status",
                            "Weakness Abstraction",
                            "Description",
                            "Extended Description",
                        )
                    )
                    if i
                    else " ".join(headers)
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
            b = a
            reason = "no candidate" if not ranked else "unambiguous exact"
            if ranked and (len(ranked) > 1 or a == "NIL"):
                # A fresh local query per cell, identical evidence can share an LLM verdict.
                opts = {}
                answers = {}
                for letter, (q, score) in zip("AB", ranked):
                    lab = next(idx.graph.query(f"<{WD + q}> <{LABEL}> ?v"))["v"]
                    opts[letter] = (
                        lab[:39] + " " + idx.items[q][1][:42] + " " + str(score)
                    )
                    answers[letter] = q
                prior = next(
                    (k for k, x in answers.items() if x == a),
                    "NIL" if a == "NIL" else "other",
                )
                hint = (
                    ("CWE " + code[:7] + " " + context[len(code) :].strip()[:39])
                    if i
                    else "security CSV header"
                )
                msg = f"{hint} | {v[:69]} | initial {prior}. Graph matches with context scores:"
                choice = s.ask("reviewer", msg, opts | {"N": "none"})
                b = answers.get(choice, "NIL")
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
                context=context[:220],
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
