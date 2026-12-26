"""Запуск существующего llama.cpp на loopback. Допускаются явные пути."""

import argparse
import subprocess
from pathlib import Path


def paths():
    lab = Path(__file__).resolve().parents[3] / "Лаба 7"
    for server in sorted(lab.glob("*/runtime/llama-server.exe")):
        gguf = server.parents[1] / "models/qwen2.5-1.5b-instruct-q4_k_m.gguf"
        if gguf.is_file():
            return server, gguf
    return None, None


if __name__ == "__main__":
    server, gguf = paths()
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", type=Path, default=server)
    parser.add_argument("--model", type=Path, default=gguf)
    args = parser.parse_args()
    if not args.server or not args.model:
        parser.error("Укажите --server и --model")
    subprocess.run(
        [
            str(args.server),
            "-m",
            str(args.model),
            "--host",
            "127.0.0.1",
            "--port",
            "18091",
            "-c",
            "4096",
            "-t",
            "6",
            "-np",
            "1",
        ],
        check=True,
    )
