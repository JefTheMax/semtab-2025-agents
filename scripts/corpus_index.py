"""Read the official ZIP64 central directory for coverage checks, without downloading the full ZIP."""

import collections
import csv
import json
import struct
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from scripts.download import RAW, URL


def partial(a, b):
    p = RAW / f"range_{a}_{b}.dat"
    if p.exists():
        return p.read_bytes()
    for step in range(6):
        try:
            with requests.get(
                URL, headers={"Range": f"bytes={a}-{b}"}, stream=True, timeout=90
            ) as r:
                if r.status_code != 206 or not r.headers["Content-Range"].startswith(
                    f"bytes {a}-{b}/"
                ):
                    raise ValueError(r.status_code)
                data = r.content
                if len(data) != b - a + 1:
                    raise ValueError("incomplete")
                p.write_bytes(data)
                print(a, len(data), flush=True)
                return data
        except (requests.RequestException, ValueError):
            if step == 5:
                raise
            time.sleep(2**step)


def directory():
    end = 14604091393
    trailer = partial(end - 98, end - 1)
    magic, _, _, _, _, _, _, count, size, start = struct.unpack(
        "<4sQ2H2I4Q", trailer[:56]
    )
    if magic != b"PK\x06\x06":
        raise ValueError("ZIP64")
    span = 8 * 1024**2

    def part(i):
        return partial(i, min(i + span, start + size) - 1)

    with ThreadPoolExecutor(3) as pool:
        data = b"".join(pool.map(part, range(start, start + size, span)))
    i = 0
    for _ in range(count):
        if data[i : i + 4] != b"PK\x01\x02":
            raise ValueError(i)
        crc, packed, raw, nlen, elen, clen = struct.unpack_from("<IIIHHH", data, i + 16)
        offset = struct.unpack_from("<I", data, i + 42)[0]
        i += 46
        name = data[i : i + nlen].decode()
        if offset == 0xFFFFFFFF:
            a = i + nlen
            while a < i + nlen + elen:
                kind, length = struct.unpack_from("<HH", data, a)
                if kind == 1:
                    offset = struct.unpack_from("<Q", data, a + 4)[0]
                    break
                a += 4 + length
        i += nlen + elen + clen
        yield name, offset, packed, raw, crc


def build():
    with open(RAW / "index.csv", "w", newline="") as f:
        w = csv.writer(f)
        for row in directory():
            w.writerow(row)


def check_sample():
    # Сравнение с размерами всех CSV из каталога ZIP и независимая проверка эталонов.
    import bisect
    import statistics

    selected = {r["table"] for r in csv.DictReader(open("data/mammotab_sample.csv"))}
    expected = {
        r["table"]: int(r["size"]) for r in csv.DictReader(open("data/population.csv"))
    }
    sizes = []
    sample = []
    with open(RAW / "index.csv") as f:
        for path, offset, packed, raw, crc in csv.reader(f):
            if "/tables/" in path and path.endswith(".csv"):
                sizes.append(int(raw))
                if path[-12:-4] in expected:
                    if expected.pop(path[-12:-4]) != int(raw):
                        raise ValueError(path)
                if path[-12:-4] in selected:
                    sample.append(int(raw))
            if path.endswith("CEA_mammotab_target.csv"):
                request = int(offset), int(packed), int(crc)
            if path.endswith("CEA_mammotab_gt.csv"):
                gtstart, total, checksum = int(offset), int(packed), int(crc)
    if expected:
        raise ValueError("Missing table sizes")
    span = 8 * 1024**2
    # Длина заголовка определяется из ZIP, чтение диапазона ограничено данной записью.
    header = partial(gtstart, gtstart + 32767)
    start = gtstart + 30 + sum(struct.unpack_from("<HH", header, 26))

    def part(i):
        return partial(i, min(i + span, start + total) - 1)

    rows = collections.Counter()
    chosen = {}
    selected_bytes = {s.encode() for s in selected}
    z = zlib.decompressobj(-15)
    tail = b""
    crc = 0
    with ThreadPoolExecutor(3) as pool:
        for block in pool.map(part, range(start, start + total, span)):
            unpacked = z.decompress(block)
            crc = zlib.crc32(unpacked, crc)
            lines = (tail + unpacked).split(b"\n")
            tail = lines.pop()
            for line in lines:
                key = line[:8]
                flag = line[-4:-1]
                rows[
                    "NIL" if flag == b"NIL" else "UNKNOWN" if flag == b"OWN" else "QID"
                ] += 1
                if key in selected_bytes:
                    t, r, c, q = line.strip().decode().split(",")
                    chosen[t, int(r), int(c)] = q.split("/")[-1]
    if crc != checksum or not z.eof or tail:
        raise ValueError("GT integrity")
    labels = {k: v for k, v in chosen.items() if v != "UNKNOWN"}
    output = Path("data/ground_truth/mammotab/cea.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps([[*k, v] for k, v in sorted(labels.items())]))
    # Берём координаты из отдельной записи оригинального ZIP, без чтения ответов.
    gtstart, total, checksum = request
    header = partial(gtstart, gtstart + 32767)
    start = gtstart + 30 + sum(struct.unpack_from("<HH", header, 26))
    z = zlib.decompressobj(-15)
    tail = b""
    crc = 0
    targets = set()
    with ThreadPoolExecutor(2) as pool:
        for block in pool.map(part, range(start, start + total, span)):
            unpacked = z.decompress(block)
            crc = zlib.crc32(unpacked, crc)
            lines = (tail + unpacked).split(b"\n")
            tail = lines.pop()
            for line in lines:
                if line[:8] in selected_bytes:
                    t, r, c = line.strip().decode().split(",")
                    targets.add((t, int(r), int(c)))
    if crc != checksum or not z.eof or tail:
        raise ValueError("Target integrity")
    target_file = Path("data/targets/mammotab.json")
    target_file.parent.mkdir(exist_ok=True, parents=True)
    target_file.write_text(json.dumps(sorted(targets)))
    print(
        "Official coordinate sets",
        len(targets),
        len(labels),
        len(chosen),
        len(labels.keys() - targets),
    )
    bins = statistics.quantiles(sizes, n=10)

    def stats(data):
        return dict(
            count=len(data),
            median=statistics.median(data),
            mean=statistics.mean(data),
            deciles=[
                sum(1 for e in data if bisect.bisect(bins, e) == i) for i in range(10)
            ],
        )

    info = dict(
        corpus=stats(sizes),
        sample=stats(sample),
        thresholds_bytes=bins,
        corpus_gt=rows,
        sample_gt=collections.Counter(
            v if v in ("NIL", "UNKNOWN") else "QID" for v in chosen.values()
        ),
        request_count=len(targets),
        missing_targets=len(labels.keys() - targets),
        extra_targets=len(targets - labels.keys()),
        unknown_requested=len(targets & (chosen.keys() - labels.keys())),
    )
    Path("results/sampling.json").write_text(json.dumps(info, indent=2))
    (RAW / "official.json").write_text(json.dumps([[*k, v] for k, v in labels.items()]))
    print(info)


if __name__ == "__main__":
    build()
    check_sample()
