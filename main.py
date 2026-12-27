"""Локальный эксперимент. Запускает и останавливает только собственный экземпляр llama.cpp."""

import argparse
import json
from pathlib import Path

import yaml

from scripts.start_model import running
from scripts.verify import verify_history
from src.llm import Model
from src.offline import local_only
from src.orchestrator import annotate


def measured(model, track, fresh, **kwargs):
    from scripts.resources import monitor

    with monitor() as resources:
        row = annotate(model, track, fresh, **kwargs)
    row["resources"] = resources
    folder = Path("results", track)
    if kwargs.get("raw"):
        folder = folder / "uncleaned"
    if kwargs.get("isolated"):
        folder = folder / "blind"
    (folder / "usage.json").write_text(json.dumps(row, indent=2))
    return row


def experiment(args):
    cfg = yaml.safe_load(Path("config/settings.yaml").read_text())
    tracks = (
        ["secu_table", "mammotab", "secu_test"] if args.track == "all" else [args.track]
    )
    if "mammotab" in tracks:
        verify_history()
    stats = Path("results/usage.json")
    data = json.loads(stats.read_text() or "{}") if stats.exists() else {}
    from scripts.versions import preserve

    preserve(args.track, args.fresh)
    with running():
        model = Model(cfg)
        for track in tracks:
            data[track] = measured(model, track, args.fresh)
            if track == "mammotab":
                data["mammo_blind"] = measured(model, track, args.fresh, isolated=True)
                from scripts.independent import run

                run(model, args.fresh)
            if track == "secu_table":
                data["secu_raw"] = measured(model, track, args.fresh, raw=True)
            if track != "secu_test":
                from scripts.controls import control
                from scripts.submission import submit

                control(track)
                for task in ["cea"] if track == "mammotab" else ["cea", "cta", "cpa"]:
                    submit(track, task)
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
