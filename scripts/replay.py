"""Повторить расчёт по зафиксированным ответам, без запуска модели."""

import json
from pathlib import Path

from scripts.controls import control
from scripts.start_model import settings
from scripts.submission import submit
from src.llm import Model
from src.offline import local_only
from src.orchestrator import annotate


class Recorded(Model):
    def __init__(self, folder):
        super().__init__(settings())
        rows = json.loads((folder / "calls.json").read_text("utf8"))
        import hashlib

        self.records = {}
        for key, r in rows.items():
            expected = hashlib.sha256(
                json.dumps(
                    [self.cfg, self.prompts[r["role"]], r["message"]], sort_keys=True
                ).encode()
            ).hexdigest()[:24]
            if expected != key:
                raise ValueError("Model or prompt mismatch")
            self.records[r["role"], r["message"]] = r

    def replay(self, role, msg, options):
        r = self.records[role, msg]
        if r["action"] not in options:
            raise ValueError(msg)
        return dict(
            action=r["action"],
            source_tokens=r.get("source_tokens", r["input"] + r["output"]),
            input=0,
            output=0,
            seconds=0,
            cached=True,
        )


def main():
    local_only()
    stats = {}
    for track, key, sub in [
        ("mammotab", "mammotab", ""),
        ("mammotab", "mammo_blind", "blind"),
        ("secu_table", "secu_table", ""),
        ("secu_table", "secu_raw", "uncleaned"),
        ("secu_test", "secu_test", ""),
    ]:
        folder = Path("results", track, sub)
        stats[key] = annotate(
            Recorded(folder),
            track,
            True,
            isolated=sub == "blind",
            raw=sub == "uncleaned",
        )
        if not sub and track != "secu_test":
            control(track)
            for task in ["cea"] if track == "mammotab" else ["cea", "cta", "cpa"]:
                submit(track, task)
    Path("results/usage.json").write_text(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
