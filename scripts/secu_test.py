"""Неоценочная часть Secu-Table. Все исходные файлы читаются из локального архива."""

import csv
import io
import json
import sys
import time
import zipfile
from pathlib import Path

import yaml

from scripts.start_model import running
from src.agents.annotator import plan
from src.agents.reviewer import audit, resolve_weakness
from src.export import export
from src.llm import Model
from src.offline import local_only
from src.preprocessing import fix_spelling, prepare, spelling_dictionary
from src.tasks.cea import weakness
from src.tasks.cpa import relation
from src.tasks.cta import classify
from src.tasks.cve import CVEIndex, annotate_cve
from src.tools.search import Index
from src.tools.sparql import CWE, LocalGraph
from src.usage import summarize


def inputs():
    csv.field_size_limit(10000000)
    with zipfile.ZipFile("data/raw/secu_table/secutable.zip") as z:
        for name in sorted(z.namelist()):
            if "/test/tables/" not in name or not name.endswith(".csv"):
                continue
            with z.open(name) as fp:
                rows = csv.reader(io.TextIOWrapper(fp, encoding="utf-8-sig"))
                headers = next(rows)
                yield prepare(Path(name).stem, headers, [r or [""] for r in rows], True)


def annotate_cwe(model, index, t):
    headers = t["headers"]
    has_id = headers[0] == "CWE-ID"
    strategy = (
        plan(model, t)
        if has_id
        else model.choose("weakness", "No ID | " + t["rows"][0][0][:80], "DI")
    )
    items = []
    sample = None
    for i, row in enumerate(t["rows"]):
        first, match, code = weakness(index, headers, row, strategy["action"])
        items.append((first, match, code))
        if first and not sample:
            sample = (" | ".join(row[:3]), first)
    review = (
        audit(model, index, sample)
        if sample
        else model.choose("reviewer", "No exact link: " + t["rows"][0][0][:90], "AR")
    )
    output = dict(cea=[], cta=[], cpa=[])
    changes = 0
    for i, (first, match, code) in enumerate(items):
        q = resolve_weakness(first, match, code, review["action"])
        changes += first != q
        if q:
            output["cea"].append([i, 0, q, q.split("/")[-1] + " applicable platform"])
    for j, h in enumerate(headers):
        c = classify(h, index) if j else (CWE + "CWE", "CWE")
        if c[0]:
            output["cta"].append([j, *c])
        if j:
            pair = relation(h, index)
            if pair[0]:
                output["cpa"].append([0, j, *pair])
    return strategy, review, changes, output


def run(model, fresh=False):
    start = time.monotonic()
    cache = Path("results/cache/test")
    cache.mkdir(parents=True, exist_ok=True)
    out = Path("results/secu_test")
    out.mkdir(parents=True, exist_ok=True)
    cve = CVEIndex(LocalGraph("graphs/sepses/cve"))
    cwe = Index(LocalGraph("graphs/sepses"), "secu_table")
    logs = []
    usage = []
    tasks = ("cea", "cta", "cpa")
    dictionary = spelling_dictionary()
    for t in inputs():
        name = t["name"]
        p = cache / (name + ".json")
        family = "CVE" if "Votes" in t["headers"] else "CWE"
        cleaned = fix_spelling(t, dictionary)
        if cleaned:
            p = cache / (name + ".clean.json")
        if not fresh and p.exists():
            a, b, changes, output = json.loads(p.read_text("utf8"))
        else:
            a, b, changes, output = (
                annotate_cve(model, cve, t)
                if family == "CVE"
                else annotate_cwe(model, cwe, t)
            )
            temp = p.with_suffix(".tmp")
            temp.write_text(json.dumps([a, b, changes, output]), encoding="utf8")
            temp.replace(p)
        usage.extend([a, b])
        logs.append(
            dict(
                cleaned=cleaned,
                table=name,
                family=family,
                rows=len(t["rows"]),
                columns=len(t["headers"]),
                tool=a["action"],
                review=b["action"],
                corrections=changes,
                **{k: len(output[k]) for k in tasks},
            )
        )
        if len(logs) % 25 == 0 or len(logs) < 3:
            print(len(logs), logs[-1], round(time.monotonic() - start, 1), flush=True)
    if len(logs) != 1478:
        raise ValueError(len(logs))

    def records(task):
        for info in logs:
            name = info["table"]
            for row in json.loads(
                (
                    cache / (name + (".clean.json" if info["cleaned"] else ".json"))
                ).read_text("utf8")
            )[-1][task]:
                yield [name + ".csv", *row]

    for task in tasks:
        export(out, task, records(task))
    (out / "decisions.json").write_text(json.dumps(logs, indent=2))
    from scripts.analysis import coverage

    coverage()
    stats = summarize(usage)
    stats.update(
        model=model.cfg["model"],
        tables=len(logs),
        stage_seconds=time.monotonic() - start,
        corrections=sum(r["corrections"] for r in logs),
    )
    (out / "usage.json").write_text(json.dumps(stats, indent=2))
    print(stats)


if __name__ == "__main__":
    local_only()
    with running():
        run(
            Model(yaml.safe_load(Path("config/settings.yaml").read_text())),
            "--fresh" in sys.argv,
        )
