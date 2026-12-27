import re
from collections import defaultdict
from functools import lru_cache

from rapidfuzz import fuzz, process

from src.tools.properties import schema
from src.tools.sparql import ALT, CWE, DESC, LABEL


def norm(v):
    return " ".join(re.findall(r"\w+", v.casefold().replace("_", " ")))


class Index:
    def __init__(self, graph, track):
        self.graph = graph
        self.names = defaultdict(list)
        self.buckets = defaultdict(list)
        self.items = {}
        self.by_code = {}
        self.by_words = defaultdict(set)
        self.fields = {}
        self.links = defaultdict(lambda: defaultdict(set))
        self.service_pages = set()
        self.column_types = {}
        if track == "mammotab":
            for row in graph.query(f"?id <{LABEL}> ?name ; <{DESC}> ?description ."):
                q = row["id"].split("/")[-1]
                self.items[q] = (row["name"], row["description"])
                self.names[norm(row["name"])].append(q)
            for row in graph.query(f"?id <{ALT}> ?label"):
                self.names[norm(row["label"])].append(row["id"].split("/")[-1])
            for row in graph.query(
                '?id ?p ?o . FILTER(STRSTARTS(STR(?p), "http://www.wikidata.org/prop/direct/"))'
            ):
                self.links[row["id"].split("/")[-1]][row["p"].split("/")[-1]].add(
                    row["o"].split("/")[-1]
                )
            for q, (name, desc) in self.items.items():
                if "disambiguation" in desc.lower() or self.links[q]["P31"] & {
                    "Q4167410",
                    "Q22808320",
                    "Q13406463",
                }:
                    self.service_pages.add(q)
            for key in list(self.names):
                self.names[key] = sorted(set(self.names[key]) - self.service_pages)
                if not self.names[key]:
                    del self.names[key]
        else:
            self.fields = schema(graph)
            for r in graph.query(
                f"?weakness <{CWE}hasApplicablePlatform> ?id ; <{LABEL}> ?name ; <{CWE}description> ?description ."
            ):
                q = r["id"]
                self.by_code[q.split("-")[-1]] = q
                self.by_words[tuple(sorted(norm(r["name"]).split()))].add(q)
                self.items[q] = (r["name"], r["description"])
                self.names[norm(r["name"])].append(q)
                self.names[norm(r["description"][:120])].append(q)
            for r in graph.query(
                f"?s <{CWE}hasApplicablePlatform> ?id ; <{ALT}> ?alias ."
            ):
                if r["id"] in self.items:
                    self.names[norm(r["alias"])].append(r["id"])
                    self.by_words[tuple(sorted(norm(r["alias"]).split()))].add(r["id"])
        self.suffix = defaultdict(list)
        self.compact = defaultdict(set)
        if track == "mammotab":
            import unicodedata

            for key in sorted(self.names):
                if len(key) >= 5:
                    self.suffix[key[-3:]].append(key)
                compact = "".join(
                    c for c in unicodedata.normalize("NFKD", key) if c.isalnum()
                )
                if len(compact) >= 3:
                    self.compact[compact].update(self.names[key])
        for key in sorted(self.names):
            self.buckets[key[:2]].append(key)

    @lru_cache(maxsize=60000)
    def search(self, text, approx=False):
        key = norm(text)
        if not key:
            return []
        result = [(q, 100) for q in set(self.names.get(key, []))]
        if (not result or not self.by_code) and approx and len(key) >= 5:
            for s, score, _ in process.extract(
                key, self.buckets[key[:2]], scorer=fuzz.ratio, limit=3, score_cutoff=84
            ):
                result.extend((q, score) for q in self.names[s])
        if approx and self.compact and len(key) >= 3:
            import unicodedata

            compact = "".join(
                c for c in unicodedata.normalize("NFKD", key) if c.isalnum()
            )
            result.extend((q, 98) for q in self.compact.get(compact, ()))
            if not result and len(key) >= 6 and key[0].isalpha():
                for s, score, _ in process.extract(
                    key,
                    self.suffix.get(key[-3:], ()),
                    scorer=fuzz.ratio,
                    limit=3,
                    score_cutoff=87,
                ):
                    result.extend((q, score) for q in self.names[s])
            if not result:
                # Поиск основного названия без примечания или должности в скобках.
                principal = norm(re.split(r"\s*\(|,\s+|\s+\|\s+", text, 1)[0])
                if len(principal) >= 4 and principal != key:
                    result.extend((q, 90) for q in self.names.get(principal, ()))
        unique = {}
        for q, score in result:
            unique[q] = max(score, unique.get(q, 0))
        return sorted(unique.items())
