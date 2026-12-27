"""Разовая загрузка только редакций кандидатов. Эталонные ответы не используются."""

import csv
import gzip
import hashlib
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from scripts.enrich import lookup, search
from scripts.history import CACHE, parse, query, run, save
from scripts.population import DEST
from scripts.snapshot import PACK, ROOT, build, pack
from src.tools.search import norm


def refresh(batch):
    if not batch:
        return
    try:
        reply = query(
            action="query",
            prop="revisions",
            revids="|".join(str(n) for n in batch.values()),
            rvprop="ids|timestamp|content",
            rvslots="main",
        )
        for page in reply["query"]["pages"]:
            q = page["title"]
            row = parse(q, page)
            if row["revid"] != batch[q]:
                raise ValueError(q)
            save(q, row)
            del batch[q]
    except (KeyError, ValueError):
        if len(batch) == 1:
            raise
    if batch:
        if len(batch) == 1:
            raise RuntimeError(batch)
        pairs = list(batch.items())
        refresh(dict(pairs[: len(pairs) // 2]))
        refresh(dict(pairs[len(pairs) // 2 :]))


def discover(entries):
    known = set()
    for r in entries:
        if r["status"] == "ok" and "disambiguation" not in r["description"].lower():
            known.update(norm(s) for s in [r["label"], r["title"], *r["aliases"]])
    texts = Counter()
    for p in sorted(DEST.glob("*.json")):
        for row in json.loads(p.read_text("utf8"))["rows"]:
            for field in row:
                if not any(c.isalpha() for c in field):
                    continue
                for term in re.split(r"\s+[|/;]\s+|,\s+|[()]|\s+[-–]\s+", field):
                    v = term.strip(' .:;*†‡![]"')
                    if (
                        2 <= len(v) <= 62
                        and v[0].isupper()
                        and norm(v) not in known
                        and not re.search(r"[\d|<>{}]", v)
                    ):
                        texts[v] += 1
    variants = sorted(texts)
    for t in list(variants):
        if t.isupper() and len(t) > 5:
            variants.append(t.title())
    top = sorted(
        texts,
        key=lambda s: (
            -texts[s],
            not s.istitle(),
            hashlib.sha256(s.encode()).hexdigest(),
        ),
    )[:520]
    result = {}
    with ThreadPoolExecutor(3) as pool:
        for i, batch in enumerate(
            pool.map(
                lookup, [variants[i : i + 36] for i in range(0, len(variants), 36)]
            )
        ):
            for q in sorted(batch):
                result.setdefault(q, "variant_title")
        print("variants", len(variants), len(result), flush=True)
        for i, qs in enumerate(pool.map(search, top)):
            for q in sorted(qs):
                result.setdefault(q, "variant_alias")
            if i % 100 == 0:
                print("terms", i, len(result), flush=True)
    return result


def main():
    CACHE.mkdir(exist_ok=True, parents=True)
    with open(ROOT / "previous_index.csv") as f:
        ids = {r["qid"]: r["origin"] for r in csv.DictReader(f)}
    with gzip.open(PACK, "rt", encoding="utf8") as f:
        entries = [r for r in map(json.loads, f) if r["qid"] in ids]
    assert len(entries) == len(ids)
    pending = []
    for r in entries:
        q = r["qid"]
        path = CACHE / (q + ".json")
        if not path.exists():
            save(q, r)
        old = json.loads(path.read_text("utf8"))
        if old["status"] == "ok" and old.get("fields_version") != 25:
            pending.append((q, r["revid"]))
    stage = CACHE.parent / "more_ids.json"
    with ThreadPoolExecutor(1) as prep:
        future = None if stage.exists() else prep.submit(discover, entries)
        with ThreadPoolExecutor(2) as pool:
            print("historical revisions", len(pending), flush=True)
            for i, _ in enumerate(
                pool.map(
                    refresh,
                    [dict(pending[i : i + 28]) for i in range(0, len(pending), 28)],
                )
            ):
                if i % 50 == 0:
                    print("refreshed batches", i, flush=True)
        if future:
            stage.write_text(json.dumps(future.result()))
    links = Counter()
    for q in ids:
        r = json.loads((CACHE / (q + ".json")).read_text("utf8"))
        for key in (
            "P17",
            "P27",
            "P19",
            "P54",
            "P69",
            "P108",
            "P641",
            "P131",
            "P106",
            "P495",
            "P136",
        ):
            links.update(
                k for k in r.get("properties", {}).get(key, []) if k not in ids
            )
    for q, origin in json.loads(stage.read_text()).items():
        ids.setdefault(q, origin)
    for q, count in links.most_common(240):
        ids.setdefault(q, "variant_link")
    print("extended", len(ids), flush=True)
    run(ids)
    for q in ids:
        row = json.loads((CACHE / (q + ".json")).read_text("utf8"))
        if row["status"] == "ok" and row.get("fields_version") != 25:
            raise ValueError(q)
    with (ROOT / "candidates.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["qid", "origin"])
        w.writerows(sorted(ids.items()))
    pack(ids)
    build()


if __name__ == "__main__":
    main()
