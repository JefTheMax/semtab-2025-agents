"""Сначала анализ соседей, затем поиск и независимая проверка спорных ячеек."""

from src.agents.reviewer import review
from src.tasks.cea import column_profile, ranked
from src.tools.properties import properties
from src.tools.sparql import LABEL, WD


def strategy(session, index, rows):
    context = " / ".join(" | ".join(v[:20] for v in row[:5])[:85] for row in rows[:2])

    def probe(action):
        results = []
        for row in rows[:3]:
            for value in row:
                candidates = index.search(value)
                if not candidates:
                    continue
                q = candidates[0][0]
                if action == "L":
                    fact = index.items[q][0][:24]
                elif action == "S":
                    hit = next(index.graph.query(f"<{WD + q}> <{LABEL}> ?name"), None)
                    fact = hit["name"][:22] if hit else "unknown"
                else:
                    facts = properties(index.graph, WD + q)
                    fact = index.items[q][1][:28] + " facts=" + str(len(facts))
                results.append(fact)
                if len(results) >= 3:
                    return ", ".join(results)
        return ", ".join(results) or "no exact match"

    choice = session.loop(
        "annotator",
        "CEA infer topic from adjacent cells " + context,
        probe,
        lambda: dict(H="people", G="places", T="sport", O="other"),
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
        return initial
    prompt = (
        "CEA "
        + ("ambiguous" if initial != "NIL" else "unlinked")
        + " rerank "
        + ", ".join(band(r) for r in candidates)
    )

    # При близких совпадениях передаём различающие названия и описания,
    # скрывая технические идентификаторы. Порядок задаёт контекст каждой строки.
    if len(candidates) > 1 and abs(candidates[0][2] - candidates[1][2]) < 8:
        labels = [" ".join(index.items[q])[:54] for q, *_ in candidates]
        prompt += (
            " cell "
            + text[:35]
            + " topic "
            + dict(P="persons", G="places", S="sports", O="general")[topic]
            + " alternatives "
            + " vs ".join(labels)
        )

    def probe(action):
        signals = []
        for q, sim, score in candidates:
            if action == "L":
                hit = any(other == q for other, _ in index.search(text, True))
                signals.append("found" if hit else "missing")
            elif action == "P":
                props = properties(index.graph, WD + q)
                signals.append("rich" if len(props) > 6 else "few properties")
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
        return ", ".join(signals)

    options = {
        k: "rank " + str(i + 1) + " " + band(r)
        for i, (k, r) in enumerate(zip("AB", candidates))
    }
    answers = {k: r[0] for k, r in zip("AB", candidates)}
    if initial == "NIL" or len(text.strip()) <= 2:
        options["N"] = "NIL when weak"
        answers["N"] = "NIL"
    return review(
        session,
        "cea",
        coords,
        prompt,
        initial,
        probe,
        lambda: options,
        lambda: answers,
        dict(alternatives=candidates, topic=topic, neighbors=context[:80]),
    )


def annotate_cells(session, index, t, out, before):
    rows = t["rows"]
    topic, plan = strategy(session, index, rows)
    profile = column_profile(index, rows)
    for i, row in enumerate(rows):
        for j, text in enumerate(row):
            context = " ".join(row[:j] + row[j + 1 :])[:180]
            classes = profile.get(j, set())
            exact = ranked(index, text, context, topic, False, classes)
            first = exact[0][0] if exact else "NIL"
            final = first
            if len(exact) > 1 or (
                not exact and len(text) >= 5 and any(c.isalpha() for c in text)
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
