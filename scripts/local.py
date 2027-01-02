"""Проверка, повторный расчёт или полный прогон без доступа в Интернет."""

import argparse
import sys
import unittest

from scripts.evaluate import main as evaluate
from scripts.verify import check
from src.offline import local_only


def run():
    local_only()
    p = argparse.ArgumentParser()
    p.add_argument(
        "mode",
        choices=[
            "demo",
            "wiki",
            "complete",
            "replay",
            "ready",
            "verify",
            "evaluate",
            "resume",
            "fresh",
            "smoke",
            "report",
        ],
        nargs="?",
        default="verify",
    )
    args = p.parse_args()
    if args.mode == "demo":
        from scripts.demo import main

        main()
        return
    check()
    if args.mode == "replay":
        from scripts.replay import main

        main()
    if args.mode == "complete":
        from scripts.complete_run import experiment as complete

        complete()
    if args.mode == "wiki":
        from scripts.secu_wiki import experiment

        experiment()

    if args.mode == "ready":
        from scripts.portable import members

        logs = {p for p in members() if p.startswith("data/cleaning/")}
        if len(logs) != 1554:
            raise RuntimeError("Выполните python -m scripts.prepare_data secu")
        print("Local inputs OK", len(logs))
        return
    if args.mode == "report":
        import runpy

        runpy.run_module("scripts.report", run_name="__main__")
        return
    if args.mode == "smoke":
        from scripts.start_model import running, settings
        from src.llm import Model
        from src.tools.sparql import LocalGraph

        cfg = settings()
        for folder in cfg["graphs"].values():
            assert len(LocalGraph(folder).store) > 0
        with running():
            llm = Model(cfg)
            for role in ("annotator", "reviewer"):
                out = llm.choose(
                    role,
                    "Check an ambiguous label. L=label search S=SPARQL P=properties",
                    "LSP",
                )
                print(role, out["action"], out["input"] + out["output"], "tokens")
        return
    if args.mode in ("resume", "fresh", "smoke", "report"):
        from main import experiment

        experiment(argparse.Namespace(fresh=args.mode == "fresh", track="all"))
        from scripts.secu_wiki import experiment as wiki

        wiki(args.mode == "fresh")
        from scripts.complete_run import experiment as complete

        complete(args.mode == "fresh")
    if args.mode != "verify":
        evaluate()
    suite = unittest.defaultTestLoader.discover("tests")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        sys.exit(1)


if __name__ == "__main__":
    run()
