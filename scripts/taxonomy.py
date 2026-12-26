"""Расширение RDF нейтральными полями каталога и библиографическими связями."""

import json
import re
from pathlib import Path

from pyoxigraph import Literal as L
from pyoxigraph import NamedNode as N
from pyoxigraph import Quad, RdfFormat

from scripts.cve_index import DCT, FOLDER, SUBJECT, VOCAB
from src.tools.sparql import CWE, LABEL, TYPE

BASE = "http://w3id.org/sepses/resource/cwe/"
DOMAIN = "http://www.w3.org/2000/01/rdf-schema#domain"
RANGE = "http://www.w3.org/2000/01/rdf-schema#range"


def extend(graph, root):
    ids = set((FOLDER / "ids.txt").read_text().splitlines())
    graph.load(path=FOLDER / "CVE.ttl", format=RdfFormat.TURTLE)
    # Dublin Core для описания записи в локальной проекции.
    graph.add(
        Quad(
            N(DCT + "description"),
            N(TYPE),
            N("http://www.w3.org/2002/07/owl#DatatypeProperty"),
        )
    )
    for item in root.findall("./{*}Weaknesses/{*}Weakness"):
        code = "CWE-" + item.get("ID")
        s = N(BASE + code)
        rows = []

        def put(a, p, b):
            rows.append(Quad(a, N(p), b))

        for name in ["Status", "Abstraction", "Structure", "Name", "ID"]:
            if item.get(name):
                put(s, CWE + name.lower(), L(item.get(name)))
        for tag, cls in [
            ("Related_Weaknesses", "RelatedWeakness"),
            ("Modes_Of_Introduction", "ModeOfIntroduction"),
            ("Common_Consequences", "CommonConsequence"),
            ("Detection_Methods", "DetectionMethod"),
            ("Potential_Mitigations", "PotentialMitigation"),
        ]:
            for i, child in enumerate(item.findall("{*}" + tag + "/*")):
                obj = N(BASE + cls + "/" + code + "-" + str(i))
                put(s, CWE + "has" + cls, obj)
                put(obj, TYPE, N(CWE + cls))
                if child.get("CWE_ID"):
                    put(obj, CWE + "relatedCWE", N(BASE + "CWE-" + child.get("CWE_ID")))
                    put(obj, CWE + "relatedWeaknessNature", L(child.get("Nature", "")))
        for child in item.findall("{*}Applicable_Platforms/*"):
            attr = child.tag.split("}")[-1]
            if attr in ("Language", "Technology", "Paradigm") and child.get("Name"):
                put(
                    N(BASE + "applicablePlatform/" + code),
                    CWE + "applicablePlatform" + attr,
                    L(child.get("Name")),
                )
        for child in item.findall("{*}Related_Attack_Patterns/*"):
            if child.get("CAPEC_ID"):
                put(
                    s,
                    CWE + "hasCAPEC",
                    N(
                        "http://w3id.org/sepses/resource/capec/CAPEC-"
                        + child.get("CAPEC_ID")
                    ),
                )
        for ref in item.findall(
            "{*}Observed_Examples/{*}Observed_Example/{*}Reference"
        ):
            for c in re.findall(r"CVE-\d{4}-\d{4,}", ref.text or ""):
                if c in ids:
                    v = N(SUBJECT + c)
                    put(v, TYPE, N(VOCAB + "CVE"))
                    put(v, LABEL, L(c))
                    put(v, VOCAB + "hasCWE", s)
        graph.extend(rows)
    body = f"?record <{VOCAB}hasCWE> ?class . ?class <{CWE}hasRelatedWeakness> ?node . ?node <{CWE}relatedCWE> ?other"
    counts = {}
    for p in [
        VOCAB + "hasCWE",
        CWE + "hasRelatedWeakness",
        CWE + "hasApplicablePlatform",
        CWE + "hasCAPEC",
    ]:
        counts[p] = len(list(graph.query("SELECT * WHERE { ?a <" + p + "> ?b }")))
    assert all(counts.values())
    info = dict(
        version=root.get("Version"),
        date=root.get("Date"),
        triples=len(graph),
        counts=counts,
        query="SELECT * WHERE { " + body + " }",
        paths=len(list(graph.query("SELECT * WHERE { " + body + " }"))),
    )
    print(info)
    Path("results/taxonomy.json").write_text(json.dumps(info, indent=2))
