"""Локальный вызов llama.cpp с ограниченным выбором инструмента."""

import time
from pathlib import Path
from urllib.parse import urlsplit

import requests


class Model:
    def __init__(self, cfg):
        self.cfg = cfg
        self.prompts = {
            p.stem: p.read_text("utf8") for p in Path("prompts").glob("*.md")
        }
        self.http = requests.Session()
        self.http.trust_env = False
        u = urlsplit(cfg["endpoint"])
        if u.scheme != "http" or u.hostname != "127.0.0.1" or u.port != 18091:
            raise ValueError("Only the local llama.cpp server is supported")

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
                    self.cfg["endpoint"],
                    json=payload,
                    timeout=90,
                    allow_redirects=False,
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
