"""Случайная выборка из всего каталога без использования разметки."""

import bisect
import csv
import io
import random
import statistics
import struct
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from scripts.download import RAW, URL
from scripts.prepare_data import save
from src.preprocessing import prepare

MANIFEST = Path("data/population.csv")
SEED = 20250720
DEST = Path("data/prepared/population")
thread = threading.local()


def draw():
    rows = []
    with open(RAW / "index.csv") as f:
        for n, o, p, l, c in csv.reader(f):
            if "/tables/" in n and n.endswith(".csv"):
                rows.append((int(l), n[-12:-4], int(o), int(p), int(c)))
    assert len(rows) == 838930
    rows.sort()
    bins = statistics.quantiles([r[0] for r in rows], n=10)
    rng = random.Random(SEED)
    selected = []
    for i in range(10):
        a = bisect.bisect_left(rows, (bins[i - 1],)) if i else 0
        b = bisect.bisect_left(rows, (bins[i],)) if i < 9 else len(rows)
        for j, (size, name, offset, packed, crc) in enumerate(
            rng.sample(rows[a:b], 50)
        ):
            selected.append(
                [
                    name,
                    offset,
                    packed,
                    size,
                    crc,
                    i + 1,
                    "development" if j < 32 else "holdout",
                ]
            )
    with MANIFEST.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["table", "offset", "packed", "size", "crc", "decile", "split"])
        w.writerows(selected)
    print(len(selected), bins, flush=True)


def groups():
    with MANIFEST.open() as f:
        rows = sorted(csv.DictReader(f), key=lambda r: int(r["offset"]))
    group = []
    for row in rows:
        if (DEST / (row["table"] + ".json")).exists():
            continue
        if group and int(row["offset"]) - int(group[0]["offset"]) > 350000:
            yield group
            group = []
        group.append(row)
    if group:
        yield group


def extract(group):
    if not hasattr(thread, "http"):
        thread.http = requests.Session()
    a = int(group[0]["offset"])
    b = int(group[-1]["offset"]) + int(group[-1]["packed"]) + 256
    for i in range(8):
        try:
            with thread.http.get(
                URL, headers={"Range": f"bytes={a}-{b}"}, stream=True, timeout=(12, 45)
            ) as res:
                if res.status_code == 429:
                    time.sleep(max(15, int(res.headers.get("Retry-After", "30"))))
                    continue
                if res.status_code != 206 or not res.headers.get(
                    "Content-Range", ""
                ).startswith(f"bytes {a}-{b}/"):
                    raise ValueError(res.status_code)
                data = res.content
                if len(data) != b - a + 1:
                    raise ValueError("short")
                break
        except (ValueError, requests.RequestException) as e:
            print(a, str(e)[:45], flush=True)
            time.sleep(2**i)
    else:
        raise ValueError(a)
    for r in group:
        start = int(r["offset"]) - a
        name = r["table"]
        assert data[start : start + 4] == b"PK\x03\x04"
        nl, el = struct.unpack_from("<HH", data, start + 26)
        assert data[start + 30 : start + 30 + nl].endswith((name + ".csv").encode())
        pos = start + 30 + nl + el
        method = struct.unpack_from("<H", data, start + 8)[0]
        if method not in (0, 8):
            raise ValueError(("ZIP method", method))
        blob = data[pos : pos + int(r["packed"])]
        raw = blob if method == 0 else zlib.decompress(blob, -15)
        assert len(raw) == int(r["size"]) and zlib.crc32(raw) == int(r["crc"])
        rows = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
        headers = next(rows)
        t = prepare(name, headers, list(rows))
        save(DEST / (name + ".json"), t)
    return len(group)


def download():
    csv.field_size_limit(10000000)
    if not MANIFEST.exists():
        draw()
    DEST.mkdir(parents=True, exist_ok=True)
    batches = list(groups())
    print("ranges", len(batches), flush=True)
    with ThreadPoolExecutor(3) as pool:
        for i, n in enumerate(pool.map(extract, batches)):
            if i % 20 == 0:
                print(i, n, flush=True)
    assert len(list(DEST.glob("*.json"))) == 500


if __name__ == "__main__":
    download()
