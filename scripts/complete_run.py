"""Target-only CEA on the fully annotated sample. Gold is read only in scoring."""

import gzip
import json
import re
import time
from collections import Counter, defaultdict

from scripts.complete_graph import PACK
from scripts.guard import apply
from scripts.complete_sample import DEST, ROOT, TARGET
from scripts.snapshot import facts, validate
from scripts.start_model import contextual_settings as settings
from scripts.start_model import running
from src.agents.annotator import Session
from src.agents.contextual import describe, snippet, verify
from src.export import export
from src.llm import Model
from src.offline import local_only
from src.tasks.cea import CUES, column_profile, ranked
from src.tools.search import Index, norm
from src.tools.sparql import WD, LocalGraph


def index():
    graph = LocalGraph("graphs/wikidata")
    with gzip.open(PACK, "rt", encoding="utf8") as f:
        for row in map(json.loads, f):
            validate(row)
            if row["status"] == "ok":
                graph.store.extend(list(facts(row)))
    return Index(graph, "mammotab")


def context_kind(rows, j):
    text = " ".join(
        v[:45] for row in rows[:20] for k, v in enumerate(row) if j != k
    ).casefold()
    if re.search(
        r"\b(goal|league|football|coach|club|team|season|player|match)\b", text
    ):
        return "sports"
    if re.search(r"\b(province|city|country|district|county|region|capital)\b", text):
        return "geography"
    if re.search(r"\b(actor|cast|film|director|role|album|artist|song)\b", text):
        return "arts"
    if re.search(r"\b(19|20)\d\d\b", text):
        return "years"
    return "other"


def neighbors(row, j, limit=235):
    positions = sorted(
        (k for k, v in enumerate(row) if k != j and v), key=lambda k: abs(j - k)
    )
    return (
        snippet(
            " | ".join(f"col{k}={snippet(row[k], 76)}" for k in positions[:5]), limit
        )
        or "(no nonempty neighbor)"
    )


def topic(session, idx, rows, j):
    # Include literal examples and the adjacent columns before any graph lookup.
    samples = []
    for pos in sorted({0, len(rows) // 2, len(rows) - 1}):
        row = rows[pos]
        if j < len(row) and row[j]:
            samples.append(snippet(row[j], 45) + " beside " + neighbors(row, j, 74))
    if not samples:
        samples = [
            snippet(r[j], 45) + " beside " + neighbors(r, j, 74)
            for r in rows
            if j < len(r) and r[j]
        ][:2]
    kind = context_kind(rows, j)
    examples = [row[j] for row in rows[:20] if j < len(row) and row[j]]

    def probe(action):
        types = Counter()
        matches = []
        for v in examples:
            choices = idx.search(v)
            if not choices:
                continue
            q = choices[0][0]
            if len(matches) < 2:
                matches.append(snippet(describe(idx, q), 80))
            if action == "S":
                if (
                    next(
                        idx.graph.query(
                            f"<{WD + q}> <http://www.wikidata.org/prop/direct/P31> <{WD}Q5>"
                        ),
                        None,
                    )
                    is not None
                ):
                    types["people"] += 1
                    continue
            if action == "P" and "Q5" in idx.links[q].get("P31", ()):
                types["people"] += 1
                continue
            desc = idx.items[q][1].casefold()
            types[next((k for k, p in CUES.items() if re.search(p, desc)), "O")] += 1
        lead = types.most_common(1)[0][0] if types else "none"
        return (
            {"P": "people", "G": "places", "S": "teams", "O": "other"}.get(lead, lead)
            + "; graph examples: "
            + (" / ".join(matches) or "none")
        )

    mode = session.loop(
        "annotator",
        "Infer column type. Neighboring cells suggest "
        + kind
        + ". Target values and neighbors: "
        + " / ".join(samples),
        probe,
        lambda: dict(H="people", G="places", T="teams", O="other"),
    )
    return {"H": "P", "T": "S"}.get(mode, mode), session.steps[:], kind


def experiment(fresh=True):
    start = time.monotonic()
    idx = index()
    targets = defaultdict(list)
    for t, i, j in json.loads(TARGET.read_text()):
        targets[t].append((i, j))
    plans = {}
    work = []
    before = []
    after = []
    with running(settings()):
        session = Session(Model(settings()), "complete", fresh)
        for t, points in sorted(targets.items()):
            rows = json.loads((DEST / (t + ".json")).read_text("utf8"))["rows"]
            plans[t] = {
                j: topic(session, idx, rows, j) for j in sorted({j for i, j in points})
            }
            profile = column_profile(idx, rows)
            for i, j in points:
                row = rows[i]
                v = row[j]
                context = neighbors(row, j)
                mode, steps, kind = plans[t][j]
                pool = ranked(idx, v, context, mode, False, profile[j])
                initial = pool[0][0] if pool else "NIL"
                before.append(
                    [t + ".csv", i, j, initial, idx.items.get(initial, ("",))[0]]
                )
                work.append(
                    (t, i, j, v, context, mode, steps, profile[j], pool, initial)
                )
        export(ROOT / "before", "cea", before)
        for t, i, j, v, context, mode, steps, classes, exact, a in work:
            session.table = t
            b = a
            menu = {}
            reason = "single label"
            session.steps = []
            pool = exact
            if len(exact) != 1 or norm(idx.items[a][0]) != norm(v):
                pool = [
                    r
                    for r in ranked(idx, v, context, mode, True, classes)
                    if r[1] >= 90 or r[2] >= 100
                ]
                reason = "no candidate"
                if pool:
                    category = dict(P="people", G="places", S="teams", O="general")[
                        mode
                    ]
                    b, choice, menu = verify(
                        session,
                        idx,
                        v,
                        "column=" + category + " | " + context,
                        a,
                        [(x, z) for x, y, z in pool],
                    )
                    reason = "review " + choice
            after.append([t + ".csv", i, j, b, idx.items.get(b, ("",))[0]])
            session.record(
                "cea",
                [i, j],
                a,
                b,
                reason,
                steps + session.steps,
                value=v,
                context=context,
                menu=menu,
                candidates=pool[:3],
            )
        export(ROOT / "reviewer", "cea", after)
        (ROOT / "decisions.json").write_text(json.dumps(plans, indent=1))
        stats = session.save()
        apply()
    stats.update(
        elapsed_seconds=time.monotonic() - start + stats["prior_elapsed"],
        device="CPU",
        model=settings()["model"],
        tables=len(plans),
    )
    (ROOT / "usage.json").write_text(json.dumps(stats, indent=2))
    print(stats)


if __name__ == "__main__":
    local_only()
    experiment(False)
