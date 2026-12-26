"""Сборка, протоколирование и проверка исторического подграфа."""

import collections
import csv
import gzip
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from pyoxigraph import Literal as L
from pyoxigraph import NamedNode as N
from pyoxigraph import Quad, RdfFormat, Store

from scripts.expand import ambiguous
from scripts.history import ASOF, BASE, CACHE, PIDS, run
from src.tools.sparql import ALT, DESC, LABEL, WD

ROOT = Path("results/history")
PACK = ROOT / "wikidata-20240720.jsonl.gz"
DIRECT = "http://www.wikidata.org/prop/direct/"
SCHEMA = "http://schema.org/"


def candidates():
    with open(ROOT / "candidates.csv", encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    ids = {r["qid"]: r["origin"] for r in rows}
    if len(ids) != len(rows) or not ids:
        raise ValueError("Duplicate or missing IDs")
    return ids


def validate(row):
    q = row["qid"]
    if not re.fullmatch("Q[1-9][0-9]*", q):
        raise ValueError(q)
    if row["status"] in ("missing", "no_revision_by_cutoff"):
        if "revid" in row:
            raise ValueError(q)
        return
    if row["status"] not in ("ok", "redirect", "no_en_label"):
        raise ValueError(q)
    if not isinstance(row["revid"], int) or row["revid"] <= 0:
        raise ValueError(q)
    stamp = row["timestamp"]
    if not stamp.endswith("Z") or datetime.fromisoformat(
        stamp
    ) > datetime.fromisoformat(ASOF):
        raise ValueError("Недопустимая дата " + q)
    if row["status"] == "ok" and not row["label"]:
        raise ValueError(q)
    if set(row.get("properties", {})) - set(PIDS):
        raise ValueError(q)


def pack(ids):
    tmp = PACK.with_suffix(".tmp")
    with tmp.open("wb") as f, gzip.GzipFile(fileobj=f, mode="wb", mtime=0) as stream:
        for q in sorted(ids):
            row = json.loads((CACHE / (q + ".json")).read_text("utf8"))
            if q != row["qid"]:
                raise ValueError(q)
            validate(row)
            stream.write(
                (json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n").encode()
            )
    tmp.replace(PACK)


def facts(row):
    s = N(WD + row["qid"])
    for pred, obj in [
        (LABEL, row["label"]),
        (DESC, row["description"]),
        (SCHEMA + "version", str(row["revid"])),
        (SCHEMA + "dateModified", row["timestamp"]),
    ]:
        yield Quad(s, N(pred), L(obj))
    for alias in set([row["title"], *row["aliases"]]):
        if alias:
            yield Quad(s, N(ALT), L(alias))
    for p, values in row["properties"].items():
        for v in values:
            yield Quad(s, N(DIRECT + p), N(WD + v) if v.startswith("Q") else L(v))


def build():
    ids = candidates()
    graph = Store()
    counts = collections.Counter()
    included = collections.Counter()
    seen = set()
    ledger = []
    stamps = []
    with gzip.open(PACK, "rt", encoding="utf8") as f:
        for line in f:
            r = json.loads(line)
            validate(r)
            q = r["qid"]
            if q in seen:
                raise ValueError("Duplicate " + q)
            origin = ids[q]
            seen.add(q)
            counts[r["status"]] += 1
            if r["status"] == "ok":
                included[origin.split(":")[0]] += 1
                stamps.append(r["timestamp"])
                graph.extend(list(facts(r)))
            revision = r.get("revid", "")
            url = (
                f"https://www.wikidata.org/w/index.php?title={q}&oldid={revision}"
                if revision
                else ""
            )
            ledger.append(
                [
                    q,
                    origin,
                    r["status"],
                    revision,
                    r.get("timestamp", ""),
                    int(ambiguous(r)),
                    url,
                ]
            )
    if set(ids) != seen:
        raise ValueError("Candidate list does not match snapshot")
    info = dict(
        cutoff=ASOF,
        requested=len(ids),
        statuses=counts,
        included=included,
        entities=counts["ok"],
        triples=len(graph),
        latest=max(stamps),
        earliest=min(stamps),
        disambiguation=sum(x[-2] for x in ledger if x[2] == "ok"),
        sha256=hashlib.sha256(PACK.read_bytes()).hexdigest(),
    )
    BASE.mkdir(parents=True, exist_ok=True)
    tmp = BASE / "local.nq.tmp"
    graph.dump(output=tmp, format=RdfFormat.N_QUADS)
    tmp.replace(BASE / "local.nq")
    with (ROOT / "revisions.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "qid",
                "origin",
                "status",
                "revision_id",
                "timestamp_utc",
                "disambiguation",
                "source",
            ]
        )
        w.writerows(ledger)
    (ROOT / "summary.json").write_text(json.dumps(info, indent=2))
    print(info)


if __name__ == "__main__":
    if "--fetch" in sys.argv:
        run(candidates())
    if "--pack" in sys.argv or "--fetch" in sys.argv:
        pack(candidates())
    build()
