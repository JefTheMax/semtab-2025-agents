"""Сборка двух локальных RDF-проекций, без использования целевых меток."""

import json
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import requests
import yaml
from pyoxigraph import Literal as L
from pyoxigraph import NamedNode as N
from pyoxigraph import Quad, RdfFormat, Store

from src.tools.sparql import ALT, CWE, DESC, LABEL, TYPE, WD


def sepses(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name, url in [
        (
            "CWE.ttl",
            "https://raw.githubusercontent.com/sepses/cyber-kg-converter/master/src/main/resources/owl/CWE.ttl",
        ),
        (
            "CWE-2019.ttl",
            "https://raw.githubusercontent.com/sepses/cyber-kg-converter/1bb8268da/src/main/resources/owl/CWE.ttl",
        ),
        ("cwe.zip", "https://cwe.mitre.org/data/xml/cwec_latest.xml.zip"),
    ]:
        if not (folder / name).exists():
            r = requests.get(url, timeout=120)
            r.raise_for_status()
            (folder / name).write_bytes(r.content)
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
                Quad(platform, N(LABEL), L(code + " applicable platform")),
            ]
        )
    return graph


def wiki(folder):
    graph = Store()
    for f in sorted(folder.glob("*.json")):
        triples = []
        for q, label, desc, title, aliases in json.loads(f.read_text("utf8")):
            s = N(WD + q)
            triples.extend([Quad(s, N(LABEL), L(label)), Quad(s, N(DESC), L(desc))])
            triples.extend(Quad(s, N(ALT), L(v)) for v in [title] + aliases if v)
        graph.extend(triples)
    return graph


if __name__ == "__main__":
    paths = yaml.safe_load(Path("config/settings.yaml").read_text())["graphs"]
    for name, build in [("sepses", sepses), ("wikidata", wiki)]:
        if len(sys.argv) > 1 and name not in sys.argv:
            continue
        folder = Path(paths[name])
        graph = build(folder)
        if not bool(graph.query("ASK { ?s ?p ?o }")):
            raise ValueError(name)
        graph.dump(output=folder / "local.nq", format=RdfFormat.N_QUADS)
        print(name, len(graph))
