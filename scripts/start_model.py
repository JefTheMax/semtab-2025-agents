"""Запуск локального сервера llama.cpp. Модель и DLL находятся внутри проекта."""

import argparse
import os
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import requests
import yaml


def settings():
    return yaml.safe_load(Path("config/settings.yaml").read_text("utf8"))


def paths():
    root = Path(__file__).resolve().parents[1]
    cfg = settings()
    folder = root / "runtime"
    if os.name == "nt" and (folder / "vulkan" / "llama-server.exe").exists():
        folder = folder / "vulkan"
    return folder / (
        "llama-server.exe" if os.name == "nt" else "llama-server"
    ), root / "models" / cfg["model"]


def device(server):
    if settings()["accelerator"] == "CPU":
        return ["--device", "none", "-ngl", "0"]
    import re

    res = subprocess.run(
        [str(server), "--list-devices"],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=30,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    for line in (res.stdout + res.stderr).splitlines():
        hit = re.search(r"(Vulkan[0-9]+): (.*)", line)
        if hit and settings()["accelerator"] in hit[2]:
            return ["--device", hit[1], "-ngl", "99", "-fa", "on"]
    return ["-ngl", "0"]


def command(server, model):
    for p in (server, model):
        if not p.is_file():
            raise FileNotFoundError(p)
    return [
        str(server),
        "-m",
        str(model),
        "--alias",
        model.name,
        "--host",
        "127.0.0.1",
        "--port",
        "18091",
        "-c",
        str(settings()["context"]),
        "-b",
        "256",
        "-ub",
        "128",
        *device(server),
        "-t",
        "2",
        "-tb",
        "2",
        "-np",
        "1",
    ]


@contextmanager
def running():
    server, model = paths()
    with requests.Session() as client:
        client.trust_env = False

        def ready():
            try:
                r = client.get(
                    "http://127.0.0.1:18091/v1/models", timeout=3, allow_redirects=False
                )
                if r.status_code == 503:
                    return False
                if not r.ok or model.name not in [x["id"] for x in r.json()["data"]]:
                    raise RuntimeError("Порт 18091 занят другой моделью")
                return True
            except requests.ConnectionError:
                return False

        if ready():
            if settings()["accelerator"] == "CPU":
                raise RuntimeError(
                    "Порт занят. Нельзя подтвердить режим CPU существующего сервера."
                )
            yield
            return
        Path("results").mkdir(exist_ok=True)
        with open("results/server.log", "w", encoding="utf8") as log:
            proc = subprocess.Popen(
                command(server, model),
                stdout=log,
                stderr=log,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            try:
                for _ in range(90):
                    if proc.poll() is not None:
                        raise RuntimeError("Ошибка запуска. См. results/server.log")
                    if ready():
                        break
                    time.sleep(1)
                else:
                    raise TimeoutError("Сервер не готов")
                yield
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=20)


if __name__ == "__main__":
    server, model = paths()
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", type=Path, default=server)
    parser.add_argument("--model", type=Path, default=model)
    args = parser.parse_args()
    subprocess.run(command(args.server, args.model), check=True)
