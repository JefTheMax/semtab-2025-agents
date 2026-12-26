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
        if track == "mammotab":
            for row in graph.query(f"?id <{LABEL}> ?name ; <{DESC}> ?description ."):
                q = row["id"].split("/")[-1]
                self.items[q] = (row["name"], row["description"])
                self.names[norm(row["name"])].append(q)
            for row in graph.query(f"?id <{ALT}> ?label"):
                self.names[norm(row["label"])].append(row["id"].split("/")[-1])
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
        for key in self.names:
            self.buckets[key[:2]].append(key)

    @lru_cache(maxsize=60000)
    def search(self, text, approx=False):
        key = norm(text)
        if not key:
            return []
        result = [(q, 100) for q in set(self.names.get(key, []))]
        if not result and approx and len(key) >= 5:
            for s, score, _ in process.extract(
                key, self.buckets[key[:2]], scorer=fuzz.ratio, limit=3, score_cutoff=84
            ):
                result.extend((q, score) for q in self.names[s])
        return sorted(result)
