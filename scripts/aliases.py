"""Дополнительный поиск по исходному тексту. В рабочий RDF попадают только версии на дату."""

import csv
import gzip
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from scripts.enrich import search
from scripts.history import CACHE, run
from scripts.population import DEST
from scripts.snapshot import PACK, ROOT, build, candidates, pack
from src.tools.search import norm


def terms():
    with gzip.open(PACK, "rt", encoding="utf8") as f:
        known = {
            norm(t)
            for r in map(json.loads, f)
            if r["status"] == "ok" and "disambiguation" not in r["description"].lower()
            for t in (r["label"], r["title"], *r["aliases"])
        }
    counts = Counter()
    for p in sorted(DEST.glob("*.json")):
        for row in json.loads(p.read_text("utf8"))["rows"]:
            for v in row:
                v = v.strip(' .:;*†‡![]"')
                if (
                    4 <= len(v) <= 60
                    and re.fullmatch(r"[^\W\d_][\w '.,()&/-]+", v)
                    and v[0].isupper()
                    and norm(v) not in known
                ):
                    counts[v] += 1
    return sorted(
        counts,
        key=lambda v: (not (2 <= len(v.split()) <= 4), -counts[v], not v.istitle(), v),
    )[:1200]


def main():
    ids = candidates()
    log = CACHE.parent / "aliases.json"
    found = json.loads(log.read_text()) if log.exists() else {}
    with ThreadPoolExecutor(3) as pool:
        words = [v for v in terms() if v not in found]
        for i, (v, qs) in enumerate(zip(words, pool.map(search, words)), 1):
            found[v] = sorted(qs)
            if i % 50 == 0:
                print(i, flush=True)
                log.write_text(json.dumps(found))
    log.write_text(json.dumps(found))
    for qs in found.values():
        for q in qs:
            ids.setdefault(q, "text_alias")
    run(ids)
    with (ROOT / "candidates.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["qid", "origin"])
        w.writerows(sorted(ids.items()))
    pack(ids)
    build()


if __name__ == "__main__":
    main()
