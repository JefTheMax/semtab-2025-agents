"""Сборка двух локальных RDF-проекций, без использования целевых меток."""

import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import requests
import yaml
from pyoxigraph import Literal as L
from pyoxigraph import NamedNode as N
from pyoxigraph import Quad, RdfFormat, Store

from src.tools.sparql import CWE, LABEL, TYPE


def sepses(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name, url in [
        (
            "CWE.ttl",
            "https://raw.githubusercontent.com/sepses/cyber-kg-converter/0dc8258090f1e6bc5ea9f1c58fd0220e21e517c7/src/main/resources/owl/CWE.ttl",
        ),
        (
            "CWE-2019.ttl",
            "https://raw.githubusercontent.com/sepses/cyber-kg-converter/1bb8268da/src/main/resources/owl/CWE.ttl",
        ),
        (
            "cwe.rml",
            "https://raw.githubusercontent.com/sepses/cyber-kg-converter/0dc8258090f1e6bc5ea9f1c58fd0220e21e517c7/src/main/resources/rml/cwe-xml.rml",
        ),
        ("cwe-2025.zip", "https://cwe.mitre.org/data/xml/cwec_v4.17.xml.zip"),
        ("cwe.zip", "https://cwe.mitre.org/data/xml/cwec_v5.1.xml.zip"),
    ]:
        if not (folder / name).exists():
            r = requests.get(url, timeout=120)
            r.raise_for_status()
            (folder / name).write_bytes(r.content)
    import hashlib
    import json

    pins = json.loads(Path("config/sources.json").read_text())
    for name, sha in pins.items():
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != sha:
            raise ValueError("Source version mismatch: " + name)
    graph = Store()
    graph.load(path=folder / "CWE.ttl", format=RdfFormat.TURTLE)
    graph.load(path=folder / "CWE-2019.ttl", format=RdfFormat.TURTLE)
    with zipfile.ZipFile(folder / "cwe.zip") as f:
        root = ET.fromstring(f.read(f.namelist()[0]))
    base = "http://w3id.org/sepses/resource/cwe/"
    for node in root.findall("./{*}Weaknesses/{*}Weakness"):
        code = "CWE-" + node.get("ID")
        s = N(base + code)
        platform = N(base + "applicablePlatform/" + code)
        desc = " ".join("".join(node.find("{*}Description").itertext()).split())
        graph.extend(
            [
                Quad(s, N(TYPE), N(CWE + "CWE")),
                Quad(s, N(LABEL), L(node.get("Name"))),
                Quad(s, N(CWE + "description"), L(desc)),
                Quad(s, N(CWE + "hasApplicablePlatform"), platform),
                Quad(platform, N(TYPE), N(CWE + "ApplicablePlatform")),
                Quad(
                    platform,
                    N(LABEL),
                    L(
                        "Applicable platform for "
                        + node.get("Name")
                        + " ("
                        + code
                        + ")"
                    ),
                ),
            ]
        )
    from scripts.taxonomy import extend

    extend(graph, root)
    return graph


if __name__ == "__main__":
    from scripts.cve_index import registry
    from scripts.snapshot import build

    paths = yaml.safe_load(Path("config/settings.yaml").read_text())["graphs"]
    if len(sys.argv) == 1 or "sepses" in sys.argv:
        folder = Path(paths["sepses"])
        registry()
        graph = sepses(folder)
        if not bool(graph.query("ASK { ?s ?p ?o }")):
            raise ValueError("empty graph")
        graph.dump(output=folder / "local.nq", format=RdfFormat.N_QUADS)
        print("sepses", len(graph))
    if len(sys.argv) == 1 or "wikidata" in sys.argv:
        build()
