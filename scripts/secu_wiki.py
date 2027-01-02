"""CEA по координатам Wikidata Secu-Table. Файл ответов здесь не открывается."""

import json
import time
from collections import defaultdict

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
    groups = defaultdict(list)
    for t, i, j, v, h, row in inputs():
        groups["headers" if i == 0 else "weakness names"].append((t, i, j, v))

    def candidates(v):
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
            return max(ratio(norm(name), w) for w in terms) + 12 * min(3, relevance)

        return sorted(
            (q for q in ids if q in idx.items and q not in idx.service_pages),
            key=lambda q: (-score(q), q),
        )

    before = []
    after = []
    plans = {}
    with running():
        s = Session(Model(settings()), "secu_wiki", fresh)
        for kind, rows in groups.items():
            examples = list(
                dict.fromkeys(v for t, i, j, v in rows if v and candidates(v))
            )[:3]
            sample = examples[0]
            q = candidates(sample)[0]

            def probe(a, q=q, sample=sample):
                if a == "L":
                    return str([idx.items[x][0] for x in candidates(sample)[:3]])[:140]
                if a == "S":
                    return str(next(idx.graph.query(f"<{WD + q}> <{LABEL}> ?v"), None))
                return str(idx.items[q]) + str(sorted(idx.links[q])[:6])

            prompt = (
                f"Wikidata CEA for CWE {kind}. Choose a rule for this group. Examples: "
                + str(examples)[:190]
            )
            mode = s.loop(
                "annotator",
                prompt,
                probe,
                lambda: {"E": "exact label only", "A": "allow exact aliases too"},
            )
            steps = s.steps[:]
            review = s.loop(
                "reviewer",
                prompt + " Initial rule " + mode + " may miss synonyms.",
                probe,
                lambda: {
                    "K": "keep",
                    "R": "rerank by security description and expanded terms",
                },
            )
            steps += s.steps
            plans[kind] = dict(
                initial=mode, review=review, steps=steps, count=len(rows)
            )
            for t, i, j, v in rows:
                ranked = candidates(v)
                exact = [
                    x
                    for x in ranked
                    if norm(idx.items[x][0]) == norm(v)
                    or (mode == "A" and x in idx.names.get(norm(v), ()))
                ]
                a = exact[0] if exact else "NIL"
                b = ranked[0] if ranked and review == "R" else a
                for dst, x in ((before, a), (after, b)):
                    dst.append([t + ".csv", i, j, x, idx.items.get(x, ("",))[0]])
                s.table = t
                s.record("cea", [i, j], a, b, review, steps, candidates=ranked)
        export(ROOT / "before", "cea", before)
        export(ROOT, "cea", after)
        (ROOT / "decisions.json").write_text(json.dumps(plans, indent=2))
        stats = s.save()
    stats.update(
        elapsed_seconds=time.monotonic() - start,
        model=settings()["model"],
        device=settings()["accelerator"],
    )
    (ROOT / "usage.json").write_text(json.dumps(stats, indent=2))
    print(stats)


if __name__ == "__main__":
    local_only()
    experiment()
