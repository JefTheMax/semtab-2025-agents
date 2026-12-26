"""Поиск кода в локальном каталоге SEPSES. Текст описаний не публикуется."""

import re

from scripts.cve_index import VOCAB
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
