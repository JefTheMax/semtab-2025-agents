"""Однократная подготовка. Отбор по тексту, только исторические ревизии в RDF."""

import csv
import re
from concurrent.futures import ThreadPoolExecutor

from scripts.history import query, run
from scripts.snapshot import ROOT, build, pack
from scripts.wiki import titles
from src.tools.search import Index, norm
from src.tools.sparql import LocalGraph


def lookup(batch):
    try:
        response = query(
            action="wbgetentities",
            sites="enwiki",
            titles="|".join(batch),
            props="labels",
            languages="en",
        )
        return {q for q in response["entities"] if re.fullmatch(r"Q[1-9][0-9]*", q)}
    except ValueError:
        if len(batch) == 1:
            raise
        mid = len(batch) // 2
        return lookup(batch[:mid]) | lookup(batch[mid:])


def search(term):
    return {
        r["id"]
        for r in query(action="wbsearchentities", search=term, language="en", limit=3)[
            "search"
        ]
    }


def main():
    with open(ROOT / "pilot.csv") as f:
        ids = {r["qid"]: r["origin"] for r in csv.DictReader(f)}
    index = Index(LocalGraph("graphs/wikidata"), "mammotab")
    missing = [v for v in titles() if not index.search(v) and norm(v)]
    print("unmatched titles", len(missing), flush=True)
    batches = [missing[i : i + 40] for i in range(0, len(missing), 40)]
    with ThreadPoolExecutor(3) as pool:
        for i, qs in enumerate(pool.map(lookup, batches)):
            for q in qs:
                ids.setdefault(q, "stratified_title")
            if i % 25 == 0:
                print(i, len(ids), flush=True)
        terms = [v for v in missing if len(v) >= 4 and not re.search(r"[0-9]", v)][:160]
        for qs in pool.map(search, terms):
            for q in qs:
                ids.setdefault(q, "stratified_alias")
    with open(ROOT / "candidates.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["qid", "origin"])
        w.writerows(sorted(ids.items()))
    run(ids)
    pack(ids)
    build()


if __name__ == "__main__":
    main()
