"""Журнал стоимости уникальных запросов и восстановления прерванного этапа."""

import json
import time
from datetime import datetime, timezone


def now():
    return datetime.now(timezone.utc).isoformat()


class Ledger:
    def __init__(self, folder, fresh):
        self.folder = folder
        self.active = folder / "pending.jsonl"
        self.previous = {}
        self.elapsed = 0
        self.start = time.monotonic()
        self.segment = now()
        if self.active.exists() and fresh:
            self.active.rename(folder / f"interrupted-{time.time_ns()}.jsonl")
        if self.active.exists():
            data = self.active.read_bytes()
            if not data.endswith(b"\n"):
                # Сохраняем оборванную запись отдельно, продолжаем с полной строки.
                end = data.rfind(b"\n") + 1
                (folder / f"partial-{time.time_ns()}.bin").write_bytes(data[end:])
                self.active.write_bytes(data[:end])
            with self.active.open(encoding="utf8") as f:
                for line in f:
                    rec = json.loads(line)
                    self.elapsed = rec["elapsed"]
                    if rec["event"] == "call":
                        self.previous[rec["key"]] = rec["result"]
        self.stream = self.active.open("a", encoding="utf8")
        self.write("start", restorable=len(self.previous))

    def write(self, event, **data):
        row = dict(
            event=event,
            utc=now(),
            segment=self.segment,
            elapsed=self.elapsed + time.monotonic() - self.start,
            **data,
        )
        self.stream.write(json.dumps(row, separators=(",", ":")) + "\n")
        self.stream.flush()

    def finish(self):
        self.write("complete")
        self.stream.close()
        self.active.replace(self.folder / "ledger.jsonl")
