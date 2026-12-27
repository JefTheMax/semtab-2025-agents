import re
from collections import Counter, defaultdict

from src.tools.search import norm

CUES = {
    "P": "player|actor|singer|politician|author|writer|athlete|footballer|person|artist|director",
    "G": "city|town|country|village|district|state|region|island|municipality",
    "S": "team|club|league|championship|tournament",
}


def column_profile(index, rows):
    """Коллективный вывод. Голосуют только однозначные точные совпадения."""
    counts = defaultdict(Counter)
    profiles = defaultdict(set)
    for row in rows:
        for j, text in enumerate(row):
            candidates = index.search(text)
            if len(candidates) == 1:
                q = candidates[0][0]
                for prop in ("P31", "P106", "P641"):
                    counts[j, prop].update(index.links[q].get(prop, set()))
    # Идентичный тип «человек» не помогает отличить людей с разными занятиями.
    for (j, prop), count in counts.items():
        for value, n in sorted(count.items()):
            if n >= 2 and 3 * n >= sum(count.values()):
                profiles[j].add((prop, value))
    return profiles


def ranked(index, text, context, tool, approx=False, classes=None):
    candidates = index.search(text, approx)

    def score(pair):
        q, sim = pair
        label, desc = index.items[q]
        overlap = len(set(norm(context).split()) & set(norm(desc).split()))
        prior = bool(tool in CUES and re.search(CUES[tool], desc.lower()))
        facts = getattr(index, "links", {}).get(q, {})
        shared = {prop for prop, v in (classes or set()) if v in facts.get(prop, set())}
        related = {
            index.items[v][0].casefold()
            for p in (
                "P17",
                "P27",
                "P131",
                "P54",
                "P106",
                "P641",
                "P495",
                "P19",
                "P20",
                "P69",
                "P108",
                "P136",
                "P161",
                "P175",
                "P276",
                "P463",
                "P921",
            )
            for v in facts.get(p, [])
            if v in index.items
        }
        geographic = any(len(v) > 2 and v in context.casefold() for v in related)
        year = any(
            y and y in context
            for p in ("P569", "P571", "P577", "P580", "P582")
            for y in facts.get(p, [])
        )
        return (
            sim
            + min(overlap, 3) * 3
            + prior * 4
            + (norm(label) == norm(text)) * 3
            + ("P31" in shared) * 9
            + ("P106" in shared) * 9
            + ("P641" in shared) * 9
            + geographic * 8
            + year * 7
        )

    return sorted(
        ((q, sim, round(score((q, sim)), 2)) for q, sim in candidates),
        key=lambda x: (-x[2], x[0]),
    )


def rank(index, text, context, tool, approx=False, classes=None):
    candidates = ranked(index, text, context, tool, approx, classes)
    if not candidates:
        return ("NIL", "", 0)
    q, sim, _ = candidates[0]
    return q, index.items[q][0], sim


def weakness(index, headers, row, tool):
    code = index.by_code.get(row[0])
    hints = [
        v[:120]
        for h, v in zip(headers, row)
        if h.lower() in ("name", "description") and len(v) > 8
    ]
    match = None
    for text in hints:
        words = tuple(sorted(norm(text).split()))
        if len(index.by_words.get(words, set())) == 1:
            match = next(iter(index.by_words[words]))
            break
        matches = index.search(text, True)
        if matches:
            best, score = max(matches, key=lambda r: r[1])
            if score >= 92:
                match = best
                break
    if not match and hints:
        from rapidfuzz import fuzz, process

        # Независимый повторный поиск без фильтра по первым двум буквам.
        best = process.extract(
            norm(hints[0]),
            index.names.keys(),
            scorer=fuzz.ratio,
            score_cutoff=89,
            limit=3,
        )
        if (
            best
            and len(set(index.names[best[0][0]])) == 1
            and (len(best) == 1 or best[0][1] - best[1][1] >= 4)
        ):
            match = index.names[best[0][0]][0]
    if not code and not match and hints:
        from rapidfuzz import fuzz, process

        scores = process.extract(
            norm(hints[0]),
            index.names.keys(),
            scorer=fuzz.token_sort_ratio,
            score_cutoff=85,
            limit=2,
        )
        if scores and (len(scores) == 1 or scores[0][1] - scores[1][1] >= 5):
            ids = set(index.names[scores[0][0]])
            if len(ids) == 1:
                match = next(iter(ids))
    first = (code or match) if tool == "D" else code
    return first, match, code
