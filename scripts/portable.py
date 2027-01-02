"""Создание автономного ZIP64 из подготовленного проекта Windows x64."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from scripts.verify import check

ARCHIVE = Path("../SemTab-Windows-x64.zip")


def members():
    yield from json.loads(Path("offline/sha256.json").read_text())
    yield "offline/sha256.json"
    for path in sorted(Path("data/cleaning").glob("*/*.json")):
        yield path.as_posix()
    yield "data/strata.json"
    for folder, exts in {
        "scripts": (".py",),
        "src": (".py",),
        "tests": (".py",),
        "prompts": (".md",),
        "config": (".yaml", ".json"),
        "report": (".docx", ".png"),
        "results": (".csv", ".json", ".jsonl", ".gz"),
    }.items():
        for f in sorted(Path(folder).rglob("*")):
            if "cache" in f.parts or f.name.startswith("~$"):
                continue
            if f.is_file() and f.suffix in exts:
                yield f.as_posix()
    yield from [
        "README.md",
        "DEFENSE.md",
        "main.py",
        "run_local.cmd",
        "requirements.txt",
        "data/previous.csv",
    ]


def runtime():
    base = Path(sys.base_prefix)
    for fn in (
        "python.exe",
        "python3.dll",
        "python312.dll",
        "LICENSE.txt",
        "vcruntime140.dll",
        "vcruntime140_1.dll",
    ):
        yield base / fn, fn
    for root in ["DLLs", "Lib"]:
        for p in sorted((base / root).rglob("*")):
            if {
                "site-packages",
                "__pycache__",
                "test",
                "tests",
                "idlelib",
                "ensurepip",
                "tkinter",
            }.intersection(p.parts):
                continue
            if p.is_file() and p.suffix.lower() in (
                ".py",
                ".pyd",
                ".dll",
                ".pem",
                ".txt",
            ):
                yield p, p.relative_to(base).as_posix()


def main():
    if sys.version_info[:2] != (3, 12) or sys.platform != "win32":
        raise RuntimeError("Windows x64 Python 3.12 required")
    check()
    import tempfile

    tmp = ARCHIVE.with_suffix(".zip.part")
    with (
        tempfile.TemporaryDirectory() as wheels,
        ZipFile(
            tmp, "w", allowZip64=True, compression=ZIP_DEFLATED, compresslevel=3
        ) as z,
    ):
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                "--no-index",
                "--no-compile",
                "--find-links",
                "offline/wheels",
                "--target",
                wheels,
                "-r",
                "requirements.txt",
            ],
            check=True,
        )
        for name in sorted(set(members())):
            p = Path(name)
            if not p.resolve().is_relative_to(Path.cwd()):
                raise ValueError(name)
            z.write(
                p,
                "SemTab/" + name,
                compress_type=ZIP_STORED
                if p.suffix in (".gguf", ".zip", ".whl", ".gz")
                else ZIP_DEFLATED,
            )
        for path, name in runtime():
            z.write(path, "SemTab/portable/" + name)
        for p in sorted(Path(wheels).rglob("*")):
            if (
                p.is_file()
                and "bin" not in p.relative_to(wheels).parts
                and "Scripts" not in p.relative_to(wheels).parts
            ):
                z.write(
                    p, "SemTab/portable/packages/" + p.relative_to(wheels).as_posix()
                )
        z.writestr("SemTab/portable/python312._pth", "Lib\nDLLs\n.\npackages\n..\n")
        z.writestr(
            "SemTab/START.txt",
            "Распакуйте папку целиком в короткий путь. Запустите run_local.cmd для проверки. Команды в README.md.\r\n".encode(
                "utf-8-sig"
            ),
        )
    tmp.replace(ARCHIVE)
    with ARCHIVE.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    ARCHIVE.with_suffix(".sha256").write_text(sha + "  " + ARCHIVE.name + "\n")
    print(ARCHIVE, sha)


if __name__ == "__main__":
    main()
