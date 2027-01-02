"""Сначала анализ соседей, затем поиск и независимая проверка спорных ячеек."""

from src.agents.reviewer import review
from src.tasks.cea import column_profile, ranked
from src.tools.properties import properties
from src.tools.search import norm
from src.tools.sparql import WD


def examples(rows, j):
    selected = []
    for i in sorted(
        {0, len(rows) // 2, len(rows) - 1, len(rows) // 4, 3 * len(rows) // 4}
    ):
        row = rows[i]
        if j < len(row) and row[j]:
            near = [v[:16] for n, v in enumerate(row) if n != j and v]
            selected.append((row[j], ", ".join(near[:3])))
    return selected


def strategy(session, index, rows, j):
    sample = examples(rows, j)
    context = " / ".join(
        f"{v[:30]} beside {other}"
        for v, other in (
            [sample[0], sample[len(sample) // 2], sample[-1]]
            if len(sample) > 3
            else sample
        )
    )

    def probe(action):
        found = []
        for v, _ in sample:
            links = index.search(v)
            if not links:
                continue
            q = links[0][0]
            if action == "L":
                fact = " ".join(index.items[q])[:55]
            elif action == "S":
                types = [
                    r["type"].split("/")[-1]
                    for r in index.graph.query(
                        f"<{WD + q}> <http://www.wikidata.org/prop/direct/P31> ?type"
                    )
                ]
                fact = "; ".join(
                    sorted(
                        index.items.get(t, ("person" if t == "Q5" else "other",))[0]
                        for t in types
                    )
                )[:40]
            else:
                props = properties(index.graph, WD + q)
                fact = index.items[q][1][:36] + " fields=" + str(len(props))
            if fact:
                found.append(fact)
            if len(found) == 3:
                break
        return ", ".join(found) or "no exact evidence"

    choice = session.loop(
        "annotator",
        "Classify the target values BEFORE beside. Neighbors follow beside. Sports players are people. "
        + context,
        probe,
        lambda: dict(H="people", G="places", T="sports teams", O="other"),
    )
    return dict(H="P", T="S").get(choice, choice), session.steps


def decide(session, index, coords, text, context, topic, classes, pool, initial):
    # Вопросы о равноценных признаках повторно используют решение. Для каждой
    # ячейки альтернативы и связи вычисляются заново на её собственной строке.
    def band(row):
        q, sim, score = row
        return (
            "exact"
            if sim == 100
            else "close"
            if sim >= 95
            else "similar"
            if sim >= 90
            else "weak"
        ) + (" context" if score - sim >= 8 else " lexical")

    candidates = [r for r in pool if r[1] >= 90 or r[2] >= 100][:2]
    if not candidates:
        session.record(
            "cea",
            coords,
            initial,
            initial,
            "no compatible local label after expanded search",
            [],
            alternatives=[],
            neighbors=context[:80],
            topic=topic,
            verified=False,
        )
        return initial
    prompt = (
        "CEA "
        + ("ambiguous" if initial != "NIL" else "unlinked")
        + " rerank "
        + ", ".join(band(r) for r in candidates)
    )

    prompt += (
        f" value={text[:40]} same row={context[:88]} column="
        + dict(P="person", G="location", S="sports", O="general")[topic]
    )

    def describe(row):
        q, sim, score = row
        name, desc = index.items[q]
        known = sorted(
            index.items[o][0]
            for p in ("P17", "P27", "P106", "P54", "P641", "P19", "P136")
            for o in index.links[q].get(p, [])
            if o in index.items
        )
        return (
            f"{name[:34]}, {desc[:68]}, {','.join(known[:2])[:34]} "
            + band(row)
            + f" similarity={round(sim)} evidence gain={round(score - sim)}"
        )

    def probe(action):
        signals = []
        for q, sim, score in candidates:
            if action == "L":
                hit = any(other == q for other, _ in index.search(text, True))
                signals.append("found" if hit else "missing")
            elif action == "P":
                props = properties(index.graph, WD + q)
                features = sorted(
                    {
                        p["property"].split("/")[-1]
                        for p in props
                        if "/prop/direct/" in p["property"]
                    }
                )
                signals.append(
                    "fields "
                    + ",".join(features[:6])
                    + " "
                    + describe((q, sim, score))[-45:]
                )
            else:
                types = list(
                    index.graph.query(
                        f"<{WD + q}> <http://www.wikidata.org/prop/direct/P31> ?type ."
                    )
                )
                signals.append(
                    "type supported"
                    if any(("P31", r["type"].split("/")[-1]) in classes for r in types)
                    else "type uncertain"
                )
            signals[-1] = " ".join(index.items[q])[:42] + " " + signals[-1]
        return " | ".join(signals)

    options = {k: describe(r) for k, r in zip("AB", candidates)}
    answers = {k: r[0] for k, r in zip("AB", candidates)}
    options["N"] = "no convincing match"
    answers["N"] = "NIL"
    typed = [
        q
        for q, _, _ in candidates
        if any(("P31", v) in classes for v in index.links[q].get("P31", ()))
    ]
    return review(
        session,
        "cea",
        coords,
        prompt,
        initial,
        probe,
        lambda: options,
        lambda: answers,
        dict(alternatives=candidates, topic=topic, neighbors=context[:80], typed=typed),
    )


def annotate_cells(session, index, t, out, before, isolated=False, targets=None):
    rows = t["rows"]
    plans = {}
    for j in range(max(map(len, rows))) if not isolated else ():
        if any(j < len(row) and any(c.isalpha() for c in row[j]) for row in rows):
            plans[j] = strategy(session, index, rows, j)
    if not plans and not isolated:
        plans[0] = strategy(session, index, rows, 0)
    session.column_plans = {
        str(k): dict(topic=v[0], steps=v[1]) for k, v in plans.items()
    }
    plan = next(iter(plans.values()))[1] if plans else []
    profile = {} if isolated else column_profile(index, rows)
    for i, row in enumerate(rows):
        for j, text in enumerate(row):
            if targets is not None and (i, j) not in targets:
                continue
            topic = plans.get(j, ("O", []))[0]
            context = "" if isolated else " ".join(row[:j] + row[j + 1 :])[:180]
            classes = profile.get(j, set())
            exact = ranked(index, text, context, topic, False, classes)
            first = exact[0][0] if exact else "NIL"
            final = first
            suspect = (
                len(exact) == 1
                and exact[0][2] < 108
                and norm(text) != norm(index.items[first][0])
                and any(c.isalpha() for c in text)
            )
            if (
                suspect
                or len(exact) > 1
                or (not exact and len(text) >= 3 and any(c.isalpha() for c in text))
            ):
                alternatives = ranked(index, text, context, topic, True, classes)
                final = decide(
                    session,
                    index,
                    [i, j],
                    text,
                    context,
                    topic,
                    classes,
                    alternatives,
                    first,
                )
            for dest, q in [(before, first), (out, final)]:
                dest["cea"].append([i, j, q, index.items[q][0] if q != "NIL" else ""])
    return plan
