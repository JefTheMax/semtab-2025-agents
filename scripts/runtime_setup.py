"""Разовая установка в папку проекта. При расчёте модели не загружаются из сети."""

import time
import zipfile
from pathlib import Path

import requests

from scripts.verify import digest

MODEL = "qwen2.5-7b-instruct-q4_k_m-00001-of-00002.gguf"
REV = "bb5d59e06d9551d752d08b292a50eb208b07ab1f"
BASE = f"https://huggingface.co/Qwen/Qwen2.5-7B-Instruct-GGUF/resolve/{REV}/"
SMALL = "qwen2.5-1.5b-instruct-q4_k_m.gguf"
FILES = [
    (
        SMALL,
        1117320736,
        "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e",
    ),
    (
        MODEL,
        3993201344,
        "dfce12e3862a5283ccfb88221b48480e58745165de856439950d0f22590580db",
    ),
    (
        MODEL.replace("00001", "00002"),
        689872288,
        "539cf93f78e887edea1c04e2d7d8cdaca9d01dae9c9025bcb8accbe29df3d72a",
    ),
]


def fetch(dest, url, size, sha):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and digest(dest) == sha:
        return
    tmp = dest.with_suffix(".part")
    for attempt in range(12):
        offset = tmp.stat().st_size if tmp.exists() else 0
        if offset == size:
            break
        try:
            with requests.get(
                url,
                headers={"Range": f"bytes={offset}-"} if offset else {},
                stream=True,
                timeout=(20, 90),
            ) as r:
                r.raise_for_status()
                if offset and (
                    r.status_code != 206
                    or not r.headers.get("Content-Range", "").startswith(
                        f"bytes {offset}-"
                    )
                ):
                    raise ValueError("Resume failed")
                with tmp.open("ab") as fp:
                    for block in r.iter_content(1024 * 1024):
                        fp.write(block)
                        if fp.tell() // 1048576 % 256 == 0:
                            print(dest.name, fp.tell(), flush=True)
        except (requests.RequestException, ValueError) as e:
            print(str(e)[:60], flush=True)
            time.sleep(3 + attempt)
    if not tmp.exists() or digest(tmp) != sha:
        raise ValueError(dest.name)
    tmp.replace(dest)
    print("verified", dest.name, flush=True)


def main():
    name = "llama-b12900-bin-win-vulkan-x64.zip"
    data = requests.get(
        "https://api.github.com/repos/ggml-org/llama.cpp/releases/tags/b12900",
        timeout=30,
    ).json()
    asset = next(x for x in data["assets"] if x["name"] == name)
    archive = Path("offline") / name
    fetch(
        archive,
        asset["browser_download_url"],
        asset["size"],
        asset["digest"].split(":")[1],
    )
    root = Path("runtime/vulkan")
    root.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        for n in z.namelist():
            if n.endswith((".exe", ".dll")) or "LICENSE" in n:
                (root / Path(n).name).write_bytes(z.read(n))
    for file, size, sha in FILES:
        base = (
            "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/"
            if file == SMALL
            else BASE
        )
        fetch(Path("models") / file, base + file, size, sha)


if __name__ == "__main__":
    main()
