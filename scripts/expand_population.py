"""Поиск по тексту CSV. Эталонные данные никогда не читаются."""

import collections
import csv
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor

from scripts.enrich import lookup, search
from scripts.history import CACHE, run
from scripts.population import DEST
from scripts.snapshot import ROOT, build, pack
from src.tools.search import Index, norm
from src.tools.sparql import LocalGraph


def extract(paths):
    for p in paths:
        for row in json.loads(p.read_text("utf8"))["rows"]:
            for v in row:
                if (
                    1 < len(v) < 96
                    and re.search("[A-Za-z]", v)
                    and not re.search(r"[|#<>\[\]{}]", v)
                ):
                    yield v[0].upper() + v[1:]


def main():
    with open(ROOT / "base.csv") as f:
        ids = {r["qid"]: r["origin"] for r in csv.DictReader(f)}
    if not all((CACHE / (q + ".json")).exists() for q in ids):
        raise RuntimeError("Reconstruct the seed cache from the base snapshot first")
    idx = Index(LocalGraph("graphs/wikidata"), "mammotab")
    counts = collections.Counter()
    paths = set()

    def update(values, origin):
        for qs in values:
            for q in qs:
                ids.setdefault(q, origin)
        with open(CACHE.parent / "population.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["qid", "origin"])
            w.writerows(sorted(ids.items()))

    with ThreadPoolExecutor(3) as pool:
        while len(paths) < 500:
            fresh = set(DEST.glob("*.json")) - paths
            if len(fresh) < 25 and len(paths) + len(fresh) < 500:
                time.sleep(6)
                continue
            paths.update(fresh)
            terms = collections.Counter(extract(sorted(fresh)))
            new = sorted(
                v for v in terms if v not in counts and norm(v) and not idx.search(v)
            )
            counts.update(terms)
            update(
                pool.map(lookup, [new[i : i + 38] for i in range(0, len(new), 38)]),
                "population_title",
            )
            print("tables", len(paths), "candidates", len(ids), flush=True)
            if len(paths) < 500:
                run(ids)
        words = sorted(
            [
                v
                for v in counts
                if 4 <= len(v) <= 44
                and not re.search("[0-9]", v)
                and len(idx.search(v)) != 1
            ],
            key=lambda s: (-counts[s], s),
        )
        update(pool.map(search, words[:250]), "population_alias")
    links = collections.Counter()
    for term in counts:
        for q, _ in idx.search(term):
            for prop in ("P17", "P31", "P106", "P641", "P131", "P27", "P54"):
                links.update(
                    sorted(
                        v
                        for v in idx.links[q].get(prop, [])
                        if v.startswith("Q") and v not in ids
                    )
                )
    update([[q for q, n in links.most_common(160)]], "population_related")
    run(ids)
    (ROOT / "candidates.csv").write_bytes(
        (CACHE.parent / "population.csv").read_bytes()
    )
    pack(ids)
    build()


if __name__ == "__main__":
    main()
