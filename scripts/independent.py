"""Отдельная выборка. В расширенной версии тексты включены в подготовку графа."""

import csv
import json
import random
import struct
import time
import zlib
from collections import defaultdict
from pathlib import Path

from scripts import population as pop
from src.export import export
from src.metrics import compare
from src.tools.search import Index
from src.tools.sparql import LocalGraph

DEST = Path("data/prepared/external")
OUT = Path("results/external")
GOLD = Path("data/ground_truth/external.json")


def prepare():
    from scripts.corpus_index import partial

    banned = set()
    for path in Path("data").glob("*.csv"):
        with path.open() as f:
            banned.update(row["table"] for row in csv.DictReader(f))
    banned.update(p.stem for p in Path("data/prepared/stratified").glob("*.json"))
    bins = json.loads(Path("results/sampling.json").read_text())["thresholds_bytes"]
    groups = [[] for _ in range(10)]
    from bisect import bisect

    with (pop.RAW / "index.csv").open() as f:
        for n, o, p, l, c in csv.reader(f):
            if n.endswith("CEA_mammotab_gt.csv"):
                start, total, checksum = map(int, (o, p, c))
            if "/tables/" in n and n.endswith(".csv") and n[-12:-4] not in banned:
                groups[bisect(bins, int(l))].append(
                    dict(table=n[-12:-4], offset=o, packed=p, size=l, crc=c)
                )
    rng = random.Random(20261227)
    rows = [
        dict(row, decile=i + 1)
        for i, g in enumerate(groups)
        for row in rng.sample(g, 2)
    ]
    OUT.mkdir(exist_ok=True)
    (OUT / "sample.json").write_text(json.dumps(rows, indent=2))
    DEST.mkdir(exist_ok=True)
    old = pop.DEST
    try:
        pop.DEST = DEST
        for r in rows:
            if not (DEST / (r["table"] + ".json")).exists():
                pop.extract([r])
    finally:
        pop.DEST = old
    wanted = {r["table"].encode() for r in rows}
    head = partial(start, start + 32767)
    start += 30 + sum(struct.unpack_from("<HH", head, 26))
    span = 8 * 1024**2
    z = zlib.decompressobj(-15)
    tail = b""
    crc = 0
    labels = []
    for off in range(start, start + total, span):
        buf = z.decompress(partial(off, min(off + span, start + total) - 1))
        crc = zlib.crc32(buf, crc)
        lines = (tail + buf).split(b"\n")
        tail = lines.pop()
        for line in lines:
            if line[:8] in wanted:
                t, i, j, q = line.strip().decode().split(",")
                if q != "UNKNOWN":
                    labels.append([t, int(i), int(j), q.split("/")[-1]])
    assert crc == checksum and z.eof and not tail and labels
    GOLD.write_text(json.dumps(labels))


def run(model, fresh):
    from src.agents.annotator import Session
    from src.agents.mammo import annotate_cells

    start = time.monotonic()
    session = Session(model, "external", fresh)
    index = Index(LocalGraph(model.cfg["graphs"]["wikidata"]), "mammotab")
    result = []
    for r in json.loads((OUT / "sample.json").read_text()):
        session.table = r["table"]
        t = json.loads((DEST / (session.table + ".json")).read_text("utf8"))
        out = defaultdict(list)
        annotate_cells(session, index, t, out, defaultdict(list))
        result.extend([[session.table + ".csv", *row] for row in out["cea"]])
    export(OUT, "cea", result)
    stats = session.save()
    stats.update(
        elapsed_seconds=time.monotonic() - start + stats["prior_elapsed"], tables=20
    )
    (OUT / "usage.json").write_text(json.dumps(stats, indent=2))
    return stats


def evaluate():
    from scripts.diagnostics import answers

    truth = [((t, i, j), q) for t, i, j, q in json.loads(GOLD.read_text())]
    metric, _ = compare(truth, answers("external", "cea"))
    (OUT / "metrics.json").write_text(json.dumps(metric, indent=2))
    return metric


if __name__ == "__main__":
    prepare()
