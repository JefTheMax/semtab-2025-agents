import re

from src.tools.search import norm

CUES = {
    "P": "player|actor|singer|politician|author|writer|athlete|footballer|person|artist|director",
    "G": "city|town|country|village|district|state|region|island|municipality",
    "S": "team|club|league|championship|tournament",
}


def rank(index, text, context, tool, approx=False):
    candidates = index.search(text, approx)

    def score(pair):
        q, sim = pair
        label, desc = index.items[q]
        overlap = len(set(norm(context).split()) & set(norm(desc).split()))
        prior = bool(tool in CUES and re.search(CUES[tool], desc.lower()))
        return sim + min(overlap, 3) * 3 + prior * 4 + (norm(label) == norm(text)) * 3

    if not candidates:
        return ("NIL", "", 0)
    q, confidence = max(candidates, key=score)
    return q, index.items[q][0], confidence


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
    first = (match or code) if tool == "D" else code
    return first, match, code
