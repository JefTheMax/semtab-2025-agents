"""Локальная проекция SEPSES для кодов CVE. Используются только имена записей каталога CVE."""

import re
import time
from pathlib import Path

import requests
from pyoxigraph import Literal, Quad, RdfFormat, Store
from pyoxigraph import NamedNode as N

from src.tools.sparql import LABEL, TYPE

REPO = "https://api.github.com/repos/CVEProject/cvelistV5/git/trees/"
TREE = "96c9e2dccc7933894a0656775bd32f5c7e3dc079"
SCHEMA = "https://raw.githubusercontent.com/sepses/cyber-kg-converter/0dc8258090f1e6bc5ea9f1c58fd0220e21e517c7/src/main/resources/owl/CVE.ttl"
FOLDER = Path("graphs/sepses/cve")
VOCAB = "http://w3id.org/sepses/vocab/ref/cve#"
SUBJECT = "http://w3id.org/sepses/resource/cve/"
DCT = "http://purl.org/dc/terms/"


def gettree(sha, recursive=False):
    for attempt in range(4):
        try:
            r = requests.get(
                REPO + sha, params={"recursive": "1"} if recursive else {}, timeout=80
            )
            r.raise_for_status()
            result = r.json()
            if result["truncated"] or result["sha"] != sha:
                raise ValueError(sha)
            return result["tree"]
        except requests.RequestException:
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))


def registry():
    FOLDER.mkdir(exist_ok=True, parents=True)
    if not (FOLDER / "CVE.ttl").exists():
        r = requests.get(SCHEMA, timeout=30)
        r.raise_for_status()
        (FOLDER / "CVE.ttl").write_bytes(r.content)
    if (FOLDER / "ids.txt").exists():
        return
    ids = set()
    for folder in gettree(TREE):
        if not folder["path"].isdecimal() or int(folder["path"]) > 2025:
            continue
        tmp = FOLDER / (folder["path"] + ".txt")
        if not tmp.exists():
            names = [
                Path(e["path"]).stem
                for e in gettree(folder["sha"], True)
                if re.fullmatch(r"\d+xxx/CVE-\d{4}-\d{4,}\.json", e["path"])
            ]
            if not names:
                raise ValueError(folder)
            tmp.write_text("\n".join(sorted(names)))
        ids.update(tmp.read_text().splitlines())
        print(folder["path"], len(ids), flush=True)
    (FOLDER / "ids.txt").write_text("\n".join(sorted(ids)))


def build():
    graph = Store()
    graph.load(path=FOLDER / "CVE.ttl", format=RdfFormat.TURTLE)
    rows = (FOLDER / "ids.txt").read_text().splitlines()
    if len(rows) < 200000:
        raise ValueError("Incomplete CVE registry")
    for start in range(0, len(rows), 5000):
        quads = []
        for code in rows[start : start + 5000]:
            subject = N(SUBJECT + code)
            quads.extend(
                [
                    Quad(subject, N(TYPE), N(VOCAB + "CVE")),
                    Quad(subject, N(LABEL), Literal(code)),
                    Quad(subject, N(DCT + "identifier"), Literal(code)),
                    Quad(subject, N(DCT + "isPartOf"), N("https://www.cve.org/")),
                ]
            )
        graph.extend(quads)
    graph.dump(output=FOLDER / "local.nq", format=RdfFormat.N_QUADS)
    print(len(graph))


if __name__ == "__main__":
    registry()
    build()
