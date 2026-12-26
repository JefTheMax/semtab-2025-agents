import argparse
import json
from pathlib import Path

import yaml

from src.llm import Model
from src.orchestrator import annotate, plans


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--track", choices=["secu_table", "mammotab", "all"], default="all"
    )
    parser.add_argument("--fresh", action="store_true")
    args = parser.parse_args()
    cfg = yaml.safe_load(Path("config/settings.yaml").read_text())
    model = Model(cfg)
    stats = Path("results/usage.json")
    data = json.loads(stats.read_text() or "{}") if stats.exists() else {}
    for track in ["secu_table", "mammotab"] if args.track == "all" else [args.track]:
        if args.fresh:
            for file in (Path("results/cache") / track).glob("*.json"):
                file.unlink()
        plans(model, track)
        data[track] = annotate(model, track)
        stats.write_text(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
