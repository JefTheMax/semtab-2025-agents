"""Target-only CEA on the fully annotated sample. Gold is read only in scoring."""

import gzip
import json
import re
import time
from collections import Counter, defaultdict

from scripts.complete_graph import PACK
from scripts.complete_sample import DEST, ROOT, TARGET
from scripts.snapshot import facts, validate
from scripts.start_model import running, settings
from src.agents.annotator import Session
from src.export import export
from src.llm import Model
from src.offline import local_only
from src.tasks.cea import CUES, column_profile, ranked
from src.tools.search import Index, norm
from src.tools.sparql import LABEL, WD, LocalGraph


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


def topic(session, idx, rows, j):
    # Compress examples to semantic features before asking. Reuse only identical messages.
    kind = context_kind(rows, j)
    examples = [row[j] for row in rows[:20] if j < len(row) and row[j]]

    def probe(action):
        types = Counter()
        for v in examples:
            choices = idx.search(v)
            if not choices:
                continue
            q = choices[0][0]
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
        return {"P": "people", "G": "places", "S": "teams", "O": "other"}.get(
            lead, lead
        )

    mode = session.loop(
        "annotator",
        "Infer column type. Neighboring cells suggest "
        + kind
        + ". Tool returns dominant candidate category.",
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
    with running():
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
                context = " ".join(row[:j] + row[j + 1 :])[:180]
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
                    q, sim, score = pool[0]
                    margin = score - pool[1][2] if len(pool) > 1 else 100
                    label = next(idx.graph.query(f"<{WD + q}> <{LABEL}> ?v"))["v"]
                    state = "exact" if sim == 100 else "fuzzy"
                    lead = "clear" if margin >= 8 else "small" if margin > 0 else "tie"
                    support = score - sim - 3 * (norm(v) == norm(label))
                    strength = (
                        "strong" if support >= 8 else "weak" if support > 0 else "none"
                    )
                    msg = (
                        f"CEA graph label {state}. Top margin {lead}, row or column evidence {strength}. Initial "
                        + ("NIL" if a == "NIL" else "linked")
                    )
                    choice = session.ask(
                        "reviewer",
                        msg,
                        dict(A="top candidate", K="keep initial", N="NIL"),
                    )
                    b = {"A": q, "K": a, "N": "NIL"}[choice]
                    reason = msg + " -> " + choice
            after.append([t + ".csv", i, j, b, idx.items.get(b, ("",))[0]])
            session.record(
                "cea",
                [i, j],
                a,
                b,
                reason,
                steps + session.steps,
                value=v,
                context=context[:100],
                candidates=pool[:3],
            )
        export(ROOT, "cea", after)
        (ROOT / "decisions.json").write_text(json.dumps(plans, indent=1))
        stats = session.save()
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
