"""One-off historical supplement using only table text from target coordinates."""

import gzip
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from scripts.complete_sample import DEST, ROOT, TARGET
from scripts.enrich import lookup
from scripts.history import CACHE, run
from scripts.snapshot import validate
from src.tools.search import Index
from src.tools.sparql import LocalGraph

PACK = ROOT / "historical.jsonl.gz"


def main():
    if len(list(DEST.glob("*.json"))) != 500:
        raise ValueError("Run scripts.complete_sample first")
    tables = {
        p.stem: json.loads(p.read_text("utf8"))["rows"] for p in DEST.glob("*.json")
    }
    terms = Counter(tables[t][i][j] for t, i, j in json.loads(TARGET.read_text()))
    idx = Index(LocalGraph("graphs/wikidata"), "mammotab")
    words = sorted(
        (
            w
            for w in terms
            if 2 < len(w) < 62
            and any(c.isalpha() for c in w)
            and "|" not in w
            and not idx.search(w)
        ),
        key=lambda w: (-terms[w], w),
    )
    import random

    tail = [w for w in words if terms[w] == 1]
    random.Random(20250720).shuffle(tail)
    words = ([w for w in words if terms[w] > 1] + tail)[:3500]
    print("terms", len(words), flush=True)
    with ThreadPoolExecutor(3) as pool:
        ids = set().union(
            *pool.map(lookup, [words[i : i + 36] for i in range(0, len(words), 36)])
        )
    ids = sorted(ids - idx.items.keys())
    (ROOT / "discovery.json").write_text(
        json.dumps(dict(terms=words, ids=ids), indent=1)
    )
    run(ids)
    with gzip.open(PACK, "wt", encoding="utf8") as f:
        for q in ids:
            row = json.loads((CACHE / (q + ".json")).read_text("utf8"))
            validate(row)
            f.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    main()
