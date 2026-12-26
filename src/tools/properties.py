from pyoxigraph import NamedNode

from src.tools.sparql import CWE, TYPE


def properties(graph, uri):
    return list(graph.query(f"{NamedNode(uri)} ?property ?value ."))


def schema(graph):
    fields = {"cta": {}, "cpa": {}}
    for r in graph.query(f"?id <{TYPE}> ?type"):
        if not r["id"].startswith(CWE):
            continue
        kind = r["type"].split("#")[-1]
        if kind in ("Class", "ObjectProperty", "DatatypeProperty"):
            fields["cta" if kind == "Class" else "cpa"][r["id"].split("#")[-1]] = r[
                "id"
            ]
    return fields
