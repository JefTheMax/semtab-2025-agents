"""Разовая подготовка по открытым строкам. Оценочные файлы не читаются."""

import csv
import gzip
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

import requests

from scripts.enrich import lookup
from scripts.history import CACHE, run, save
from scripts.snapshot import PACK, ROOT, build, candidates, pack
from src.tools.search import norm


def discover(folder, known):
    words = Counter()
    for p in sorted(folder.glob("*.json")):
        for row in json.loads(p.read_text("utf8"))["rows"]:
            for text in row:
                v = text.strip(" .*†‡")
                if (
                    2 <= len(v) <= 75
                    and v[0].isupper()
                    and not re.search(r"[|#<>\[\]{}]", v)
                    and norm(v) not in known
                ):
                    words[v] += 1
    return sorted(words, key=lambda v: (-words[v], not v.istitle(), v))


def main(folders):
    ids = candidates()
    with gzip.open(PACK, "rt", encoding="utf8") as f:
        entries = list(map(json.loads, f))
    CACHE.mkdir(parents=True, exist_ok=True)
    links = Counter()
    known = set()
    for r in entries:
        if not (CACHE / (r["qid"] + ".json")).exists():
            save(r["qid"], r)
        if r["status"] == "ok":
            known.update(norm(t) for t in [r["label"], r["title"], *r["aliases"]])
            for key in ("P106", "P54", "P19", "P131", "P641", "P17", "P136", "P495"):
                links.update(q for q in r["properties"].get(key, []) if q not in ids)
    for q, _ in links.most_common(120):
        ids[q] = "context_neighbor"
    client = requests.Session()
    client.headers["User-Agent"] = (
        "SemTabCoursework/3.0 (https://github.com/JefTheMax/semtab-2025-agents)"
    )
    for folder in folders:
        terms = discover(folder, known)[:800]
        print(folder, len(terms), flush=True)
        for i in range(0, len(terms), 35):
            batch = terms[i : i + 35]
            try:
                res = client.get(
                    "https://en.wikipedia.org/w/api.php",
                    params=dict(
                        action="query",
                        format="json",
                        formatversion=2,
                        prop="pageprops",
                        ppprop="wikibase_item",
                        redirects=1,
                        titles="|".join(batch),
                    ),
                    timeout=15,
                )
                res.raise_for_status()
                pages = res.json()["query"]["pages"]
                found = {
                    p["pageprops"]["wikibase_item"]
                    for p in pages
                    if "wikibase_item" in p.get("pageprops", {})
                }
                time.sleep(0.4)
            except (requests.RequestException, KeyError, ValueError):
                found = lookup(batch)
            for q in sorted(found):
                ids.setdefault(q, "context_title")
    run(ids)
    pack(ids)
    with (ROOT / "candidates.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["qid", "origin"])
        w.writerows(sorted(ids.items()))
    build()


if __name__ == "__main__":
    main(
        list(
            map(
                Path,
                sys.argv[1:] or ["data/prepared/population", "data/prepared/external"],
            )
        )
    )
