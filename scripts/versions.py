"""Снимок прошлых результатов перед очередным запуском. Только локально."""

import json
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from scripts.verify import digest


def preserve(track, fresh):
    dst = Path(".local/runs")
    dst.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    with ZipFile(dst / (stamp + ".zip"), "x", ZIP_DEFLATED, compresslevel=2) as z:
        hashes = {}
        for root in (
            "results",
            "report",
            "config",
            "prompts",
            "scripts",
            "src",
            "offline",
        ):
            for p in sorted(Path(root).rglob("*")):
                if "cache" in p.parts or p.suffix not in (
                    ".csv",
                    ".json",
                    ".jsonl",
                    ".gz",
                    ".docx",
                    ".png",
                    ".md",
                    ".yaml",
                    ".py",
                ):
                    continue
                if p.is_file() and not p.name.startswith("~$"):
                    z.write(p)
                    hashes[p.as_posix()] = digest(p)
        z.write("main.py")
        hashes["main.py"] = digest(Path("main.py"))
        z.writestr(
            "manifest.json",
            json.dumps(
                dict(utc=stamp, next_track=track, next_fresh=fresh, sha256=hashes),
                indent=2,
            ),
        )
