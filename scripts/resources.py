"""Наблюдаем пиковую нагрузку машины во время отдельного опыта."""

import ctypes
import os
import shutil
import subprocess
import threading
from contextlib import contextmanager


@contextmanager
def monitor():
    samples = []
    done = threading.Event()

    def watch():
        while not done.is_set():
            if os.name == "nt" and shutil.which("nvidia-smi"):
                try:
                    cmd = [
                        "nvidia-smi",
                        "--query-gpu=name,memory.total,memory.used",
                        "--format=csv,noheader,nounits",
                    ]
                    gpu, total, used = (
                        subprocess.check_output(
                            cmd,
                            creationflags=subprocess.CREATE_NO_WINDOW,
                            timeout=4,
                            text=True,
                        )
                        .splitlines()[0]
                        .split(",")
                    )
                    state = (ctypes.c_ulonglong * 8)()
                    state[0] = 64
                    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(state)):
                        samples.append(
                            (
                                gpu,
                                int(total),
                                int(used),
                                state[1] // 1048576,
                                (state[1] - state[2]) // 1048576,
                            )
                        )
                except (OSError, subprocess.SubprocessError, ValueError):
                    return
            done.wait(5)

    worker = threading.Thread(target=watch, daemon=True)
    worker.start()
    info = {}
    try:
        yield info
    finally:
        done.set()
        worker.join(6)
        if samples:
            gpu, total, used, ram, load = zip(*samples)
            info.update(
                gpu=gpu[0],
                gpu_total_mib=total[0],
                gpu_used_max_mib=max(used),
                ram_total_mib=ram[0],
                ram_used_max_mib=max(load),
                samples=len(samples),
            )
