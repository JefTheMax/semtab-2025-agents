"""Сбор локальной проекции Wikidata по открытому тексту, без эталонов."""

import collections
import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests


def titles():
    count = collections.Counter()
    for f in sorted(Path("data/prepared/stratified").glob("*.json")):
        for row in json.loads(f.read_text("utf8"))["rows"]:
            for s in row:
                if (
                    1 < len(s) < 96
                    and re.search("[a-zA-Z]", s)
                    and not re.search(r"[|#<>\[\]{}]", s)
                ):
                    count[s[:1].upper() + s[1:]] += 1
    return [s for s, _ in count.most_common()]


def fetch(batch):
    dest = Path("graphs/wikidata") / (
        hashlib.sha256("|".join(batch).encode()).hexdigest()[:20] + ".json"
    )
    if dest.exists():
        return
    params = dict(
        action="wbgetentities",
        sites="enwiki",
        titles="|".join(batch),
        props="labels|descriptions|aliases|sitelinks",
        languages="en",
        sitefilter="enwiki",
        format="json",
    )
    for attempt in range(4):
        try:
            r = requests.get(
                "https://www.wikidata.org/w/api.php",
                params=params,
                timeout=25,
                headers={
                    "User-Agent": "SemTabCoursework/1.0 (https://github.com/JefTheMax)"
                },
            )
            r.raise_for_status()
            data = r.json()["entities"]
            result = []
            for q, item in data.items():
                if not q.startswith("Q"):
                    continue
                title = item.get("sitelinks", {}).get("enwiki", {}).get("title", "")
                label = item["labels"].get("en", {}).get("value", title)
                desc = item["descriptions"].get("en", {}).get("value", "")
                aliases = [i["value"] for i in item["aliases"].get("en", [])]
                result.append([q, label, desc, title, aliases])
            dest.write_text(json.dumps(result), encoding="utf8")
            print(dest.stem, len(result), flush=True)
            time.sleep(0.25)
            return
        except (ValueError, KeyError, requests.RequestException) as e:
            print(str(e)[:85], flush=True)
            time.sleep(2**attempt)
    if len(batch) > 1:
        n = len(batch) // 2
        fetch(batch[:n])
        fetch(batch[n:])
    else:
        raise RuntimeError(batch)


if __name__ == "__main__":
    Path("graphs/wikidata").mkdir(parents=True, exist_ok=True)
    names = titles()
    print(len(names), flush=True)
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(fetch, [names[i : i + 50] for i in range(0, len(names), 50)]))
