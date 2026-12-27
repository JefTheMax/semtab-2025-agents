"""Проверка схем и отдельные выгрузки. Основные предсказания остаются неизменными."""

import csv
import json
import re
from collections import Counter
from pathlib import Path

from scripts.diagnostics import R, answers, load
from scripts.taxonomy import BASE
from src.export import export
from src.metrics import compare, measures
from src.tools.sparql import CWE, TYPE, LocalGraph


def mapping(record=False):
    rml = Path("graphs/sepses/cwe.rml").read_text("utf8")
    for term in (
        "rr:class cwe:CWE",
        "rr:class cwe:ApplicablePlatform",
        "rr:predicate cwe:hasApplicablePlatform",
        BASE + "applicablePlatform/CWE-{@ID}",
        BASE + "CWE-{@ID}",
    ):
        if term not in rml:
            raise ValueError(term)
    graph = LocalGraph("graphs/sepses")
    rules = []
    for kind, term in sorted(set(re.findall(r"rr:(class|predicate)\s+cwe:(\w+)", rml))):
        uri = CWE + term
        pattern = f"?s <{TYPE}> <{uri}>" if kind == "class" else f"?s <{uri}> ?o"
        n = sum(1 for _ in graph.query(pattern))
        declared = any(True for _ in graph.query(f"<{uri}> <{TYPE}> ?kind"))
        rules.append([kind, uri, int(declared), n])
    if record:
        with (R / "sepses_mapping.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(
                ["rml_term", "uri", "declared_in_local_schema", "observed_triples"]
            )
            w.writerows(rules)
    out = {}
    for row in graph.query(
        f"?s <{TYPE}> <{CWE}CWE> . ?s <{CWE}hasApplicablePlatform> ?p . ?p <{TYPE}> <{CWE}ApplicablePlatform>"
    ):
        source, platform = row["s"], row["p"]
        if source != BASE + platform.split("/")[-1] or platform in out:
            raise ValueError(row)
        out[platform] = source
    if not out:
        raise ValueError("No platform links")
    return out


def crosswalk(track, links):
    root = R / track
    families = {r["table"]: r["family"] for r in load(root / "decisions.json")}
    types = dict(answers(track, "cta"))
    titles = {
        r["p"]: r["title"]
        for r in LocalGraph("graphs/sepses").query(
            "?p <http://purl.org/dc/terms/title> ?title"
        )
    }
    counts = Counter()
    with (root / "subjects.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "table",
                "row",
                "column",
                "platform_uri",
                "subject_uri",
                "subject_class",
                "subject_title",
            ]
        )
        for (t, i, j), q in answers(track, "cea"):
            if families[t] != "CWE":
                continue
            source = links[q]
            cls = types.get((t, j), "")
            counts["checked"] += 1
            counts[
                "aligned"
                if cls == CWE + "CWE"
                else "missing"
                if not cls
                else "conflict"
            ] += 1
            writer.writerow([t + ".csv", i, j, q, source, cls, titles[q]])
    return counts


def legacy():
    old = Path("graphs/sepses/CWE-2019.ttl").read_text("utf8")
    new = Path("graphs/sepses/CWE.ttl").read_text("utf8")
    if "cwe:AplicablePlatform" not in old or "ApplicablePlatform" not in new:
        raise ValueError("Schema changed")
    for track in ("secu_table", "secu_test"):
        rows = []
        for (t, j), q in answers(track, "cta"):
            if q == CWE + "ApplicablePlatform":
                q = CWE + "AplicablePlatform"
            rows.append([t + ".csv", j, q, q.split("#")[-1]])
        export(R / track / "legacy", "cta", rows)
    truth = [
        ((t, int(j)), q) for t, j, q in load("data/ground_truth/secu_table/cta.json")
    ]
    return compare(truth, answers("secu_table", "cta", "legacy"))[0]


def gaps():
    from scripts.secu_test import inputs

    for track in ("secu_table", "secu_test"):
        root = R / track
        rejected = {}
        with (root / "reviews.jsonl").open() as f:
            for r in map(json.loads, f):
                if r["task"] == "cea" and not r["after"]:
                    rejected[r["table"], *r["coords"]] = r["reason"]
        with (root / "abstentions.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["table", "row", "column", "reason"])
            if track == "secu_table":
                present = dict(answers(track, "cea"))
                for t, j, i in load("data/targets/cea.json"):
                    k = t, int(i) - 1, int(j)
                    if k not in present:
                        w.writerow(
                            [t + ".csv", *k[1:], rejected.get(k, "no catalog match")]
                        )
            else:
                missing = load(root / "unlinked_rows.json")
                for t in inputs():
                    name = t["name"]
                    for i in missing.get(name, []):
                        r = t["rows"][i]
                        text = (
                            r[2].upper()
                            if len(r) > 2 and "Votes" in t["headers"]
                            else ""
                        )
                        why = (
                            "empty_key"
                            if not r or not r[0]
                            else "reserved"
                            if "RESERVED" in text
                            else "rejected"
                            if "REJECT" in text
                            else rejected.get(
                                (name, i, 0),
                                "missing CWE match"
                                if "Votes" not in t["headers"]
                                else "outside CVE index"
                                if re.fullmatch(r"CVE-\d{4}-\d{4,}", r[0])
                                else "invalid CVE format",
                            )
                        )
                        w.writerow([name + ".csv", i, 0, why])


def main():
    links = mapping(True)
    summary = {k: crosswalk(k, links) for k in ("secu_table", "secu_test")}
    summary["platforms"] = len(links)
    active = {
        r["qid"]
        for r in csv.DictReader((R / "history/revisions.csv").read_text().splitlines())
        if r["status"] == "ok" and r["disambiguation"] == "0"
    }
    labels = load("data/ground_truth/external.json")
    summary["external"] = dict(
        known=len(labels),
        nil=sum(q == "NIL" for *_, q in labels),
        covered=sum(q in active for *_, q in labels),
    )
    sampled = Counter()
    tables = set()
    with (R / "secu_test/reviews.jsonl").open() as f:
        for row in map(json.loads, f):
            if "sample" in row:
                sampled[row["sample"]] += 1
                tables.add(row["table"])
    summary["cve_review"] = dict(sampled, tables=len(tables))
    summary["legacy_cta"] = legacy()
    gaps()
    scopes = {}
    for key, record in load(R / "metrics.json").items():
        track, task = key.rsplit("_", 1)
        result = dict(answers(track, task))
        truth = {}
        for t, *coords, q in load(f"data/ground_truth/{track}/{task}.json"):
            ix = list(map(int, coords))
            if key == "secu_table_cea":
                ix = [ix[1] - 1, ix[0]]
            truth.setdefault((t, *ix), set()).add(q)
        hits = sum(result.get(k) in values for k, values in truth.items())
        scopes[key] = {}
        for name, keys in (
            ("known", truth.keys() & result.keys()),
            ("submission", dict(answers(track, task, "submission")).keys()),
            ("full", result.keys()),
        ):
            scopes[key][name] = measures(hits, len(keys), len(truth))
        if any(record[k] != v for k, v in scopes[key]["known"].items()):
            raise ValueError(key)
    summary["scopes"] = scopes
    (R / "reconciliation.json").write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
