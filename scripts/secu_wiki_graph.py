"""Подготовка отдельного дополнения Wikidata по тексту, без ответов."""

import csv
import gzip
import io
import json
import re
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from scripts.enrich import search
from scripts.history import CACHE, run
from scripts.snapshot import facts, validate
from src.tools.sparql import LocalGraph

ROOT = Path("results/secu_wiki")
PACK = ROOT / "historical.jsonl.gz"


def inputs():
    with zipfile.ZipFile("data/raw/secu_table/secutable.zip") as z:

        def read(fn):
            return csv.reader(
                io.StringIO(
                    z.read("secutable_v2/ground_truth/" + fn).decode("utf-8-sig")
                )
            )

        coords = defaultdict(list)
        for t, j, i in read("wikidata/cea_target.csv"):
            coords[t].append((int(i), int(j)))
        for t, points in sorted(coords.items()):
            table = json.loads(
                Path("data/prepared/secu_table", t + ".json").read_text("utf8")
            )
            rows = [table["headers"], *table["rows"]]
            for i, j in points:
                yield t, i, j, rows[i][j], rows[0][j], rows[i]


def variants(v):
    v = v.strip()
    if not v:
        return []
    options = [v, *re.findall(r"['(]([^()']{3,55})[)']", v)]
    if v == "CWE-ID":
        options.append("Common Weakness Enumeration")
    if v == "Related Attack Patterns":
        options.append("attack pattern")
    if v == "Weakness Abstraction":
        options.append("abstraction")
    if " " in v:
        options.append(v.split()[-1])
    return list(dict.fromkeys(s for s in options if 2 <= len(s) <= 100))


def graph():
    g = LocalGraph("graphs/wikidata")
    with gzip.open(PACK, "rt", encoding="utf8") as f:
        for row in map(json.loads, f):
            validate(row)
            if row["status"] == "ok":
                g.store.extend(list(facts(row)))
    return g


def main():
    ROOT.mkdir(exist_ok=True)
    terms = Counter()
    for t, i, j, v, h, row in inputs():
        for term in variants(v)[:2]:
            if len(term) > 2 and not re.search(r"[<>|{}]", term):
                terms[term] += 1
    words = [s for s, n in terms.most_common() if n >= 1][:160]
    ids = defaultdict(list)
    with ThreadPoolExecutor(3) as pool:
        for word, qs in zip(words, pool.map(search, words)):
            for q in sorted(qs):
                ids[q].append(word)
    print(len(words), len(ids), flush=True)
    run(ids)
    with gzip.open(PACK, "wt", encoding="utf8") as f:
        for q in sorted(ids):
            r = json.loads((CACHE / (q + ".json")).read_text("utf8"))
            validate(r)
            f.write(json.dumps(r) + "\n")
    (ROOT / "sources.json").write_text(json.dumps(ids, indent=2))


if __name__ == "__main__":
    main()
