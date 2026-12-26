"""Локальный вызов llama.cpp с ограниченным выбором инструмента."""

import os
import time
from pathlib import Path

import requests


class Model:
    def __init__(self, cfg):
        self.cfg = cfg
        self.prompts = {
            p.stem: p.read_text("utf8") for p in Path("prompts").glob("*.md")
        }
        self.http = requests.Session()

    def choose(self, role, text, options):
        start = time.monotonic()
        payload = dict(
            model=self.cfg["model"],
            temperature=0,
            seed=self.cfg["seed"],
            grammar=f"root ::= [{options}]",
            max_tokens=2,
            messages=[
                dict(role="system", content=self.prompts[role]),
                dict(role="user", content=text),
            ],
        )
        for n in range(self.cfg["max_retries"] + 1):
            try:
                r = self.http.post(
                    os.getenv("LLM_URL", self.cfg["endpoint"]), json=payload, timeout=90
                )
                r.raise_for_status()
                obj = r.json()
                answer = obj["choices"][0]["message"]["content"].strip()
                if len(answer) != 1 or answer not in options:
                    raise ValueError(answer)
                u = obj["usage"]
                return dict(
                    action=answer,
                    input=u["prompt_tokens"],
                    output=u["completion_tokens"],
                    seconds=time.monotonic() - start,
                )
            except (requests.RequestException, ValueError):
                if n == self.cfg["max_retries"]:
                    raise
                time.sleep(1)
