"""Читаем независимые фрагменты ZIP64 без распаковки всего корпуса."""

import random
import struct
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
import yaml

RAW = Path("data/raw/mammotab")
URL = "https://zenodo.org/records/16562700/files/mammotab_full.zip"


def getpart(start):
    p = RAW / f"{start}.bin"
    if p.exists():
        return
    end = start + 2097151
    for n in range(5):
        try:
            with requests.get(
                URL, headers={"Range": f"bytes={start}-{end}"}, timeout=60, stream=True
            ) as r:
                if r.status_code != 206 or not r.headers["Content-Range"].startswith(
                    f"bytes {start}-{end}/"
                ):
                    raise ValueError(r.status_code)
                data = r.content
                if len(data) != end - start + 1:
                    raise ValueError("short read")
                p.write_bytes(data)
            print(start, flush=True)
            return
        except (requests.RequestException, ValueError):
            if n == 4:
                raise
            time.sleep(2**n)


def records(start):
    data = (RAW / f"{start}.bin").read_bytes()
    i = 0
    while (i := data.find(b"PK\x03\x04", i)) >= 0 and i + 30 < len(data):
        _, _, _, method, _, _, crc, size, _, name, extra = struct.unpack_from(
            "<4s5H3I2H", data, i
        )
        filename = data[i + 30 : i + 30 + name]
        i += 30 + name + extra
        if i + size > len(data):
            break
        if filename.endswith(b".json") and method == 8:
            body = zlib.decompress(data[i : i + size], -15)
            if zlib.crc32(body) != crc:
                raise ValueError(filename)
            yield Path(filename.decode()).stem, body
        i += size


def windows(seed):
    rng = random.Random(seed)
    return [i * 500000000 + rng.randrange(495000000) for i in range(26)]


if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    p = Path("data/raw/secu_table/secutable.zip")
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        r = requests.get(
            "https://huggingface.co/datasets/jiofidelus/SecuTable/resolve/main/secutable.zip",
            timeout=120,
        )
        r.raise_for_status()
        p.write_bytes(r.content)
    # Старый пилот загружается только по явному запросу.
    import sys

    if "--pilot" not in sys.argv:
        sys.exit(0)
    with ThreadPoolExecutor(3) as pool:
        list(
            pool.map(
                getpart,
                windows(
                    yaml.safe_load(Path("config/settings.yaml").read_text())["seed"]
                ),
            )
        )
