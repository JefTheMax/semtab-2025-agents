"""Контекстный выбор из разрешённых сущностей. Модель возвращает только букву."""

from src.tools.sparql import LABEL, WD


def snippet(text, limit):
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def describe(idx, q):
    label = next(idx.graph.query(f"<{WD + q}> <{LABEL}> ?v"))["v"]
    return snippet(label, 88) + " (" + snippet(idx.items[q][1], 135) + ")"


def verify(session, idx, value, context, initial, ranked):
    # Assign neutral letters deterministically, independently of reference answers.
    import hashlib
    import random

    scores = dict(ranked)
    choices = [initial]
    choices.extend(q for q, _ in ranked if q != initial and q != "NIL")
    choices = list(dict.fromkeys(choices))[:3]
    if initial != "NIL":
        choices.append("NIL")
    if len(choices) < 2:
        return initial, "K", {}
    seed = hashlib.sha256((value + "\n" + context).encode("utf8")).digest()
    random.Random(seed).shuffle(choices)
    answers = dict(zip("ABCD", choices))
    options = {}
    for letter, q in answers.items():
        text = "NIL (no matching entity)" if q == "NIL" else describe(idx, q)
        if q in scores:
            text += f" score {scores[q]:.1f}"
        options[letter] = text
    keep = next(letter for letter, q in answers.items() if q == initial)
    message = (
        f"Cell: {snippet(value, 140)}\nContext: {context}\nInitial: {keep} (keep initial)\n"
        "Choose one SPARQL match or NIL. Preserve the initial answer unless evidence supports a change."
    )
    choice = session.ask("reviewer", message, options)
    return answers[choice], choice, answers
