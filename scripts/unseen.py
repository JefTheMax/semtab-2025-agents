"""Локальная CEA для отдельной папки CSV без изменения результатов экспериментов."""

import argparse
import csv
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from scripts.start_model import running, settings
from scripts.verify import verify_history
from src.agents.annotator import Session
from src.agents.mammo import annotate_cells
from src.export import export
from src.llm import Model
from src.offline import local_only
from src.preprocessing import prepare
from src.tools.search import Index
from src.tools.sparql import LocalGraph


def read_tables(folder, no_header=False):
    for p in sorted(folder.glob("*.csv")):
        with p.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            headers = [] if no_header else next(reader, [])
            rows = list(reader)
        if not rows or not any(rows):
            raise ValueError(f"Нет строк данных в {p.name}")
        yield prepare(p.stem, headers, rows)


def main():
    local_only()
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--no-header", action="store_true")
    args = parser.parse_args()
    tables = list(read_tables(args.folder, args.no_header))
    if not tables:
        raise ValueError("Нет файлов CSV")
    snap = verify_history()
    cfg = settings()
    idx = Index(LocalGraph(cfg["graphs"]["wikidata"]), "mammotab")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    results = []
    with running():
        session = Session(Model(cfg), "cache/unseen/" + stamp, True)
        for t in tables:
            session.table = t["name"]
            out = defaultdict(list)
            annotate_cells(session, idx, t, out, defaultdict(list))
            results.extend([[session.table + ".csv", *r] for r in out["cea"]])
        export(session.folder, "cea", results)
        stats = session.save()
        stats.update(snapshot=snap["sha256"], tables=len(tables), cells=len(results))
        (session.folder / "usage.json").write_text(json.dumps(stats, indent=2))
        print(session.folder)


if __name__ == "__main__":
    main()
