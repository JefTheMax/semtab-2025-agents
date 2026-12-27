"""Wikidata на конец 20 июля 2024 UTC. Исходные версии сохраняются без примеси новых полей."""

import json
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import requests

ASOF = "2024-07-20T23:59:59Z"
BASE = Path("graphs/wikidata")
CACHE = BASE / "history"
PIDS = (
    "P31",
    "P279",
    "P17",
    "P131",
    "P27",
    "P106",
    "P641",
    "P54",
    "P361",
    "P495",
    "P569",
    "P571",
    "P577",
    "P19",
    "P20",
    "P69",
    "P108",
    "P136",
    "P161",
    "P175",
    "P276",
    "P463",
    "P580",
    "P582",
    "P921",
)
lock = threading.Lock()
local = threading.local()
next_time = 0.0


def pause(delay):
    global next_time
    with lock:
        next_time = max(next_time, time.monotonic() + delay)


def query(**params):
    global next_time
    if not hasattr(local, "session"):
        local.session = requests.Session()
        local.session.headers.update(
            {
                "User-Agent": "SemTabCoursework/2.0 (https://github.com/JefTheMax/semtab-2025-agents) python-requests"
            }
        )
    for attempt in range(7):
        with lock:
            time.sleep(max(0, next_time - time.monotonic()))
            next_time = time.monotonic() + 0.325
        try:
            res = local.session.get(
                "https://www.wikidata.org/w/api.php",
                params=dict(format="json", formatversion=2, maxlag=5, **params),
                timeout=(12, 55),
            )
            if res.status_code in (429, 503):
                pause(max(float(res.headers.get("Retry-After", 10)), 10))
            res.raise_for_status()
            obj = res.json()
            if "error" in obj:
                if obj["error"]["code"] == "maxlag":
                    pause(10)
                raise ValueError(obj["error"]["code"])
            return obj
        except (requests.RequestException, ValueError):
            if attempt == 6:
                raise
            time.sleep(min(60, 2**attempt))
    raise RuntimeError("API request failed")


def parse(q, page):
    if page.get("title") != q:
        raise ValueError(q)
    if "missing" in page:
        return dict(qid=q, status="missing")
    if not page.get("revisions"):
        return dict(qid=q, status="no_revision_by_cutoff")
    rev = page["revisions"][0]
    stamp = rev["timestamp"]
    if stamp > ASOF:
        raise ValueError("future revision")
    meta = dict(qid=q, revid=rev["revid"], timestamp=stamp)
    slot = rev["slots"]["main"]
    if "content" not in slot:
        raise ValueError("unavailable revision content")
    obj = json.loads(slot["content"])
    if "redirect" in obj:
        return dict(**meta, status="redirect", redirect=obj["redirect"])
    if obj.get("id") != q:
        raise ValueError("unexpected item")
    vals = {}
    for p in PIDS:
        for claim in (obj.get("claims") or {}).get(p, []):
            if claim.get("rank") == "deprecated":
                continue
            value = claim["mainsnak"].get("datavalue", {}).get("value", {})
            if not isinstance(value, dict):
                continue
            val = value.get("id") or value.get("time", "")[:5].lstrip("+")
            if val:
                vals.setdefault(p, []).append(val)
    title = (obj.get("sitelinks") or {}).get("enwiki", {}).get("title", "")
    label = (obj.get("labels") or {}).get("en", {}).get("value", title)
    desc = (obj.get("descriptions") or {}).get("en", {}).get("value", "")
    aliases = [i["value"] for i in (obj.get("aliases") or {}).get("en", [])]
    # Варианты из того же исторического документа, без современных меток.
    for lang in ("de", "fr", "es", "it", "pt", "ru"):
        other = (obj.get("labels") or {}).get(lang, {}).get("value")
        if other and other != label and other not in aliases:
            aliases.append(other)
    return dict(
        fields_version=25,
        **meta,
        status="ok" if label else "no_en_label",
        label=label,
        description=desc,
        title=title,
        aliases=aliases,
        properties=vals,
    )


def save(q, row):
    p = CACHE / (q + ".json")
    tmp = p.with_suffix(".part")
    tmp.write_text(json.dumps(row, ensure_ascii=False), encoding="utf8")
    tmp.replace(p)


def fetch(q):
    obj = query(
        action="query",
        prop="revisions",
        titles=q,
        rvprop="ids|timestamp|content",
        rvslots="main",
        rvstart=ASOF,
        rvdir="older",
        rvlimit=1,
    )
    row = parse(q, obj["query"]["pages"][0])
    save(q, row)
    return row["status"]


def original():
    return {q for p in BASE.glob("*.json") for q, *_ in json.loads(p.read_text("utf8"))}


def run(ids):
    CACHE.mkdir(parents=True, exist_ok=True)
    ids = sorted(set(ids) - {p.stem for p in CACHE.glob("*.json")})
    random.Random(2025).shuffle(ids)
    print(datetime.now(timezone.utc), "pending", len(ids), flush=True)
    errors = []
    with ThreadPoolExecutor(3) as pool:
        future = {pool.submit(fetch, q): q for q in ids}
        for i, f in enumerate(as_completed(future), 1):
            try:
                status = f.result()
            except Exception as e:
                errors.append(future[f])
                print(future[f], str(e)[:150], flush=True)
                continue
            if i % 50 == 0 or i < 4:
                print(datetime.now(timezone.utc), i, future[f], status, flush=True)
    if errors:
        raise RuntimeError(errors[:20])
    print("complete", len(ids), flush=True)


if __name__ == "__main__":
    run(original() if len(sys.argv) == 1 else Path(sys.argv[1]).read_text().split())
