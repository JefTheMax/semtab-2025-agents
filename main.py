"""Локальный эксперимент. Запускает и останавливает только собственный экземпляр llama.cpp."""

import argparse
import json
import time
from pathlib import Path

import yaml

from scripts.start_model import running
from scripts.verify import verify_history
from src.llm import Model
from src.offline import local_only
from src.orchestrator import annotate, plans


def experiment(args):
    cfg = yaml.safe_load(Path("config/settings.yaml").read_text())
    tracks = (
        ["secu_table", "mammotab", "secu_test"] if args.track == "all" else [args.track]
    )
    if "mammotab" in tracks:
        verify_history()
    stats = Path("results/usage.json")
    data = json.loads(stats.read_text() or "{}") if stats.exists() else {}
    with running():
        model = Model(cfg)
        for track in tracks:
            if track == "secu_test":
                from scripts.secu_test import run

                run(model, args.fresh)
                continue
            started = time.monotonic()
            if args.fresh:
                for file in (Path("results/cache") / track).glob("*.json"):
                    file.unlink()
            plans(model, track)
            data[track] = annotate(model, track)
            data[track]["elapsed_seconds"] = round(time.monotonic() - started, 3)
            temp = stats.with_suffix(".tmp")
            temp.write_text(json.dumps(data, indent=2))
            temp.replace(stats)
            print(track, data[track])


if __name__ == "__main__":
    local_only()
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--track", choices=["mammotab", "secu_table", "secu_test", "all"], default="all"
    )
    parser.add_argument(
        "--fresh", action="store_true", help="Повторить обращения к LLM"
    )
    experiment(parser.parse_args())
