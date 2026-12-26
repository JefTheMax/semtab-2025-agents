"""Поиск классов и свойств в словаре онтологии."""

import re

from rapidfuzz import fuzz


def key(s):
    s = re.sub("[^a-z]", "", s.lower()).removeprefix("has")
    return (
        s.replace("weaknessabstraction", "abstraction")
        .replace("cweid", "cwe")
        .replace("ies", "y")
        .replace("modesof", "modeof")
        .removesuffix("s")
    )


def shape(header, values, family):
    values = [s for s in values if s][:40]
    if not values:
        return "empty"

    def majority(pattern):
        return sum(bool(re.search(pattern, s, re.I)) for s in values) * 2 >= len(values)

    if majority(r"^CVE.?(?:19|20)\d{2}"):
        return "CVE"
    if majority(r"^\d+$"):
        return "number"
    if majority("https?://|www\\."):
        return "Reference"
    if majority("::|NATURE:|PHASE:|SCOPE:"):
        return "structured"
    if majority(r".{65}"):
        return "prose"
    return "short"


def scores(header, profile, family, fields, task, subject):
    from src.tasks.cpa import semantic

    term = semantic(header, profile, family, task, subject)
    return sorted(
        [
            (
                round(fuzz.ratio(key(term), key(name))) + int(name.startswith("has")),
                name,
                uri,
            )
            for name, uri in fields.items()
        ],
        reverse=True,
    )
