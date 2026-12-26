from src.tasks.cea import rank
from src.tools.properties import properties
from src.tools.sparql import WD


def audit(model, index, example):
    row, q = example
    uri = WD + q if q.startswith("Q") else q
    if not properties(index.graph, uri):
        raise ValueError(uri)
    name, desc = index.items[q]
    text = f"Row: {row[:110]}\nLink: {name[:52]} | {desc[:75]}"
    return model.choose("reviewer", text, "AR")


def revise(index, text, context, tool, initial, mode, classes=None):
    q, label, sim = initial
    if q == "NIL" and len(text) >= 5 and not text.isdecimal():
        candidate = rank(index, text, context, tool, True, classes)
        if candidate[2] >= (95 if mode == "R" else 90):
            return candidate[:2]
    if mode == "R" and 0 < sim < 100:
        return "NIL", ""
    return q, label


def resolve_weakness(first, match, code, mode):
    if not first:
        return match
    if match and match != code and mode == "R":
        return match
    return first
