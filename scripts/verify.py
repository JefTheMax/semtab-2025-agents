"""Проверки локальных данных и исторического графа без внешних запросов."""

import csv
import gzip
import hashlib
import json
import sys
from pathlib import Path

from scripts.snapshot import ASOF, PACK, ROOT, facts, validate
from src.tools.sparql import LocalGraph


def digest(p):
    with p.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_history():
    info = json.loads((ROOT / "summary.json").read_text())
    if info["cutoff"] != ASOF or digest(PACK) != info["sha256"]:
        raise ValueError("Повреждение снимка")
    with open(ROOT / "revisions.csv", encoding="utf8") as f:
        revisions = {r["qid"]: r for r in csv.DictReader(f)}
    from scripts.snapshot import candidates

    origins = candidates()
    if origins != {k: r["origin"] for k, r in revisions.items()}:
        raise ValueError("Lost provenance")
    graph = LocalGraph("graphs/wikidata")
    count = 0
    seen = set()
    with gzip.open(PACK, "rt", encoding="utf8") as f:
        for line in f:
            row = json.loads(line)
            validate(row)
            q = row["qid"]
            if q in seen:
                raise ValueError("Duplicate QID")
            seen.add(q)
            meta = revisions[q]
            if (meta["status"], meta["revision_id"], meta["timestamp_utc"]) != (
                row["status"],
                str(row.get("revid", "")),
                row.get("timestamp", ""),
            ):
                raise ValueError(q)
            if row["status"] != "ok":
                continue
            if row.get("fields_version") != 25:
                raise ValueError("Incomplete historical property set " + q)
            expected = set(facts(row))
            if not all(quad in graph.store for quad in expected):
                raise ValueError("Triple mismatch: " + q)
            count += len(expected)
    if (
        count != len(graph.store)
        or count != info["triples"]
        or seen != revisions.keys()
        or len(seen) != info["requested"]
    ):
        raise ValueError("Состав графа расходится с журналом")
    return info


def inputs():
    paths = [
        Path(x)
        for x in (
            "graphs/wikidata/local.nq",
            "graphs/sepses/local.nq",
            "graphs/sepses/cwe.zip",
            "graphs/sepses/cwe-2025.zip",
            "graphs/sepses/cve/local.nq",
            "data/raw/secu_table/secutable.zip",
            "data/mammotab_sample.csv",
            "data/population.csv",
            "config/sources.json",
            "data/pilot_sample.csv",
            "graphs/sepses/cve/ids.txt",
            "graphs/sepses/cwe.rml",
            "graphs/sepses/CWE.ttl",
            "results/external/sample.json",
            "graphs/sepses/CWE-2019.ttl",
            "graphs/sepses/cve/CVE.ttl",
            "results/history/wikidata-20240720.jsonl.gz",
            "results/secu_wiki/historical.jsonl.gz",
            "results/secu_wiki/sources.json",
            "results/complete/sample.csv",
            "results/complete/selection.json",
            "results/complete/discovery.json",
            "results/complete/historical.jsonl.gz",
        )
    ]
    for base in (
        "runtime/vulkan",
        "data/ground_truth",
        "data/targets",
        "data/prepared/external",
        "data/prepared/population",
        "data/prepared/complete",
        "data/prepared/raw_secu",
        "data/prepared/secu_table",
        "offline/wheels",
    ):
        paths.extend(sorted(p for p in Path(base).rglob("*") if p.is_file()))
    from scripts.runtime_setup import FILES

    paths.extend(Path("models", name) for name, _, _ in FILES)
    return paths


def check(write=False):
    dest = Path("offline/sha256.json")
    if write:
        from scripts.start_model import paths

        if not paths()[0].is_file() or not paths()[1].is_file():
            raise FileNotFoundError("runtime/llama-server.exe")
        manifest = {p.as_posix(): digest(p) for p in inputs()}
        from scripts.runtime_setup import FILES

        for name, size, sha in FILES:
            if manifest["models/" + name] != sha:
                raise ValueError("Unexpected weight file " + name)
        dest.parent.mkdir(exist_ok=True)
        dest.write_text(json.dumps(manifest, indent=2))
    if not dest.exists():
        raise FileNotFoundError(
            "Run python -m scripts.verify --record after installation"
        )
    if dest.exists():
        manifest = json.loads(dest.read_text())
        files = {p.as_posix(): p for p in inputs()}
        if set(files) != set(manifest):
            raise ValueError("Изменился список локальных файлов")
        bad = [p for p in manifest if digest(files[p]) != manifest[p]]
        if bad:
            raise ValueError(bad)
        print("SHA-256 OK", len(files))
    print("History OK", verify_history())


if __name__ == "__main__":
    check("--record" in sys.argv)
