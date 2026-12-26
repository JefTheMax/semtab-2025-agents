"""Поиск кода в локальном каталоге SEPSES. Текст описаний не публикуется."""

import re

from scripts.cve_index import DCT, SUBJECT, VOCAB
from src.tools.sparql import LABEL, TYPE


class CVEIndex:
    def __init__(self, graph):
        self.graph = graph
        self.codes = {
            r["code"]
            for r in graph.query(f"?s <{LABEL}> ?code ; <{TYPE}> <{VOCAB}CVE> .")
        }
        for term in ["CVE", "Reference", "hasReference"]:
            if not list(graph.query(f"<{VOCAB + term}> <{TYPE}> ?type .")):
                raise ValueError(term)

    def exact(self, text):
        return text if text in self.codes else None

    def repair(self, text):
        # Не додумывать недостающие цифры. Разрешена только очистка разделителей.
        match = re.fullmatch(
            r"CVE(\d{4})(\d{4,})", re.sub("[^A-Z0-9]", "", text.upper())
        )
        if match:
            return self.exact(f"CVE-{match[1]}-{match[2]}")


def consistent(codes, i, code):
    """После очистки проверяем порядок по обеим соседним строкам."""
    if not code or not 0 < i < len(codes) - 1:
        return False
    a, b = codes[i - 1], codes[i + 1]
    if not a or not b or not a[:9] == code[:9] == b[:9]:
        return False
    return int(a[9:]) + 1 == int(code[9:]) == int(b[9:]) - 1


def annotate_cve(model, index, table):
    codes = [row[0] if row else "" for row in table["rows"]]
    plan = model.choose("cve", " | ".join(c[:20] for c in codes[:3]), "EN")
    initial = [
        index.exact(c) or (index.repair(c) if plan["action"] == "N" else None)
        for c in codes
    ]
    example = next(
        ((v, q) for v, q in zip(codes, initial) if v != q), (codes[0], initial[0])
    )
    candidate = example[1] or index.repair(example[0])
    if candidate:
        if not list(index.graph.query(f"<{SUBJECT + candidate}> <{LABEL}> ?label .")):
            raise ValueError(candidate)
    review = model.choose(
        "check_cve", f"{example[0][:32]} -> {candidate or 'no match'}", "AR"
    )
    normalized = [index.repair(c) for c in codes]
    answers = []
    changes = 0
    for i, (text, first) in enumerate(zip(codes, initial)):
        q = index.exact(text)
        if not q and (
            review["action"] == "A" or consistent(normalized, i, normalized[i])
        ):
            q = normalized[i]
        changes += q != first
        if q:
            answers.append([i, 0, SUBJECT + q, q])
    return (
        plan,
        review,
        changes,
        dict(
            cea=answers,
            cta=[[0, VOCAB + "CVE", "CVE"], [3, VOCAB + "Reference", "Reference"]],
            cpa=[
                [0, 2, DCT + "description", "description"],
                [0, 3, VOCAB + "hasReference", "hasReference"],
            ],
        ),
    )
