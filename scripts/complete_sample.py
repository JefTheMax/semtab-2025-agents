"""Select using completeness only. Never rank by answer or by model performance."""

import bisect
import csv
import json
import random
import struct
import zlib
from pathlib import Path

from scripts import population as pop
from scripts.corpus_index import partial

ROOT = Path("results/complete")
DEST = Path("data/prepared/complete")
GOLD = Path("data/ground_truth/complete.json")
TARGET = Path("data/targets/complete.json")


def lines(entry):
    off, size, crc = map(int, entry)
    start = off + 30 + sum(struct.unpack_from("<HH", partial(off, off + 32767), 26))
    dec = zlib.decompressobj(-15)
    tail = b""
    check = 0
    step = 8 * 1024**2
    for i in range(start, start + size, step):
        raw = dec.decompress(partial(i, min(i + step, start + size) - 1))
        check = zlib.crc32(raw, check)
        batch = (tail + raw).split(b"\n")
        tail = batch.pop()
        yield from batch
    if tail or not dec.eof or check != crc:
        raise ValueError("CRC")


def prepare():
    ROOT.mkdir(exist_ok=True)
    GOLD.parent.mkdir(parents=True, exist_ok=True)
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    bins = json.loads(Path("results/sampling.json").read_text())["thresholds_bytes"]
    with open(pop.RAW / "index.csv") as f:
        for n, o, p, l, c in csv.reader(f):
            if n.endswith("CEA_mammotab_gt.csv"):
                gt = o, p, c
            if n.endswith("CEA_mammotab_target.csv"):
                request = o, p, c
    eligible = set()
    missing = set()
    for line in lines(gt):
        (missing if line.rstrip().endswith(b",UNKNOWN") else eligible).add(line[:8])
    eligible.difference_update(missing)
    print("eligible", len(eligible), flush=True)
    excluded = {
        r["table"] for r in json.loads(Path("results/external/sample.json").read_text())
    }
    groups = [[] for _ in range(10)]
    with open(pop.RAW / "index.csv") as f:
        for n, o, p, l, c in csv.reader(f):
            if (
                "/tables/" in n
                and n.endswith(".csv")
                and n[-12:-4].encode() in eligible
                and n[-12:-4] not in excluded
            ):
                i = bisect.bisect(bins, int(l))
                groups[i].append(
                    dict(
                        table=n[-12:-4], offset=o, packed=p, size=l, crc=c, decile=i + 1
                    )
                )
    rng = random.Random(20250720)
    rows = [
        r for g in groups for r in rng.sample(sorted(g, key=lambda r: r["table"]), 50)
    ]
    print(list(map(len, groups)), flush=True)
    (ROOT / "selection.json").write_text(
        json.dumps(
            dict(
                seed=20250720, eligible=len(eligible), available=list(map(len, groups))
            ),
            indent=2,
        )
    )
    manifest = ROOT / "sample.csv"
    with manifest.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    wanted = {r["table"].encode() for r in rows}

    def coords(line):
        t, i, j, *q = line.decode().strip().split(",")
        return [t, int(i), int(j), *[v.split("/")[-1] for v in q]]

    targets = [coords(x) for x in lines(request) if x[:8] in wanted]
    gold = [coords(x) for x in lines(gt) if x[:8] in wanted]
    if sorted(targets) != sorted(r[:3] for r in gold) or any(
        r[3] == "UNKNOWN" for r in gold
    ):
        raise ValueError("Incomplete")
    TARGET.write_text(json.dumps(targets))
    GOLD.write_text(json.dumps(gold))
    print(len(targets), flush=True)
    fetch()


def fetch():
    original = pop.MANIFEST, pop.DEST
    try:
        pop.MANIFEST = ROOT / "sample.csv"
        pop.DEST = DEST
        pop.download()
    finally:
        pop.MANIFEST, pop.DEST = original


if __name__ == "__main__":
    prepare()
