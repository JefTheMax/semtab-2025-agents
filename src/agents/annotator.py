"""Ограниченный цикл вызова инструментов. Кэш хранит только тождественные запросы."""

import hashlib
import json
from pathlib import Path

from src.usage import summarize

TOOLS = {"L": "label search", "S": "SPARQL", "P": "properties"}


class Session:
    def __init__(self, model, track, fresh):
        self.model = model
        self.folder = Path("results") / track
        self.folder.mkdir(parents=True, exist_ok=True)
        self.cache = Path("results/cache/loops") / track
        self.cache.mkdir(parents=True, exist_ok=True)
        self.fresh = fresh
        from src.ledger import Ledger

        self.ledger = Ledger(self.folder, fresh)
        # Продолжать серию без дискового кэша в исходном режиме.
        if self.ledger.previous and not any(
            r.get("cached") for r in self.ledger.previous.values()
        ):
            self.fresh = True
        self.restored = 0
        self.calls = {}
        self.reused = 0
        self.steps = []
        self.trace = []

    def ask(self, role, context, options):
        msg = context + "\n" + " ".join(k + "=" + v for k, v in options.items())
        key = hashlib.sha256(
            json.dumps(
                [self.model.cfg, self.model.prompts[role], msg], sort_keys=True
            ).encode()
        ).hexdigest()[:24]
        p = self.cache / (key + ".json")
        if key in self.calls:
            self.reused += 1
        else:
            if hasattr(self.model, "replay"):
                result = self.model.replay(role, msg, options)
            elif key in self.ledger.previous:
                result = self.ledger.previous[key]
                self.restored += 1
            elif not self.fresh and p.exists():
                result = json.loads(p.read_text())
                result.update(
                    source_tokens=result["input"] + result["output"],
                    input=0,
                    output=0,
                    seconds=0,
                    cached=True,
                )
            else:
                self.ledger.write("request", key=key, role=role)
                result = self.model.choose(role, msg, "".join(options))
                self.ledger.write("call", key=key, role=role, result=result)
                tmp = p.with_suffix(".tmp")
                tmp.write_text(json.dumps(result))
                tmp.replace(p)
            if result.get("cached") and key not in self.ledger.previous:
                self.ledger.write("call", key=key, role=role, result=result)
            self.calls[key] = dict(role=role, message=msg, **result)
        self.steps.append(key)
        return self.calls[key]["action"]

    def loop(self, role, question, tool, choices):
        self.steps = []
        available = TOOLS.copy()
        state = question
        options = available.copy()
        for _ in range(2):
            action = self.ask(role, state, options)
            if action not in available:
                if action == "V" and role == "reviewer":
                    return self.ask(role, state, choices())
                return action
            answer = tool(action)
            state += "\n" + available.pop(action) + " -> " + answer
            self.observation = state
            options = (
                {"V": "decide using evidence"} if role == "reviewer" else choices()
            ) | (available if len(available) == 2 else {})
        return self.ask(role, state, choices())

    def record(self, task, coords, before, after, reason, steps, **evidence):
        self.trace.append(
            dict(
                table=self.table,
                task=task,
                coords=coords,
                before=before,
                after=after,
                reason=reason,
                steps=steps,
                **evidence,
            )
        )

    def save(self):
        (self.folder / "calls.json").write_text(json.dumps(self.calls, indent=1))
        with (self.folder / "reviews.jsonl").open("w", encoding="utf8") as f:
            for row in self.trace:
                f.write(json.dumps(row, separators=(",", ":")) + "\n")
        stats = summarize([r for r in self.calls.values() if not r.get("cached")])
        self.ledger.finish()
        return dict(
            **stats,
            restored_calls=self.restored,
            prior_elapsed=self.ledger.elapsed,
            cached_tokens=sum(r.get("source_tokens", 0) for r in self.calls.values()),
            reuse=self.reused,
            cache_hits=sum("cached" in r for r in self.calls.values()),
            reviews=len(self.trace),
        )
