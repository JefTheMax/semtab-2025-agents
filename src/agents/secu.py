"""Привязка строк к локальным индексам. Проверка расхождений по отдельным координатам."""

from functools import lru_cache

from scripts.cve_index import SUBJECT, VOCAB
from src.agents.reviewer import review
from src.tasks.cea import weakness
from src.tasks.cve import consistent
from src.tools.properties import properties
from src.tools.search import norm
from src.tools.sparql import CWE, LABEL, TYPE


@lru_cache(10000)
def check(graph, uri, action):
    if not uri:
        return "absent"
    if action == "P":
        return "properties=" + str(len(properties(graph, uri)))
    if action == "L":
        return "label=" + str(
            int(next(graph.query(f"<{uri}> <{LABEL}> ?v"), None) is not None)
        )
    kind = VOCAB + "CVE" if uri.startswith(SUBJECT) else CWE + "ApplicablePlatform"
    return "typed=" + str(
        int(next(graph.query(f"<{uri}> <{TYPE}> <{kind}>"), None) is not None)
    )


def annotate(session, t, index, ontology, family, targets, output, before):
    rows = t["rows"]
    codes = [r[0] if r else "" for r in rows]
    is_cve = family == "CVE"
    exact = [index.exact(v) if is_cve else index.by_code.get(v) for v in codes]
    normalized = [index.repair(c) for c in codes] if is_cve else []
    rate = 10 * sum(bool(v) for v in exact) // max(1, len(rows))

    def uri(q):
        return SUBJECT + q if is_cve and q else q or ""

    question = (
        f"CEA {family} key {t['headers'][0]} adjacent fields "
        + ",".join(t["headers"][1:3])
        + f" exact decile {rate}/10"
    )

    def probe(a):
        q = uri(next((v for v in exact if v), None))
        return check(index.graph, q, a)

    strategies = {
        "E": "exact ID",
        "D": "normalize punctuation" if is_cve else "match name and ID",
    }
    mode = session.loop("annotator", question, probe, lambda: strategies)
    plan = session.steps
    for i, j in targets:
        q = exact[i]
        if is_cve:
            match = normalized[i]
            initial = q or (match if mode == "D" else None)
            context = (
                "sequential" if consistent(normalized, i, match) else "no sequence"
            )
        else:
            initial, match, q = weakness(index, t["headers"], rows[i], mode)
            context = "name match" if match else "no name match"
        final = initial
        if match and match != q:
            if not is_cve:
                hints = [
                    norm(v[:120])
                    for h, v in zip(t["headers"], rows[i])
                    if h in ("Name", "Description") and v
                ]

                def supports(value):
                    return sum(
                        norm(text[:120]) in hints
                        for text in index.items.get(value, ("", ""))
                        if text
                    )

                context += f" corroborating fields for name {supports(match)} for code {supports(q)}"
            question = (
                f"CEA {family} {context} existing exact identifier={int(bool(q))}"
            )

            def retry(action):
                result = check(index.graph, uri(match), action)
                if not is_cve and action == "S":
                    from scripts.taxonomy import BASE

                    for candidate in [match, q]:
                        if not candidate:
                            continue
                        code = candidate.split("/")[-1]
                        source = BASE + code
                        hits = 0
                        for h, v in zip(t["headers"], rows[i]):
                            if h in ("Weakness Abstraction", "Status") and v:
                                prop = (
                                    "abstraction"
                                    if h == "Weakness Abstraction"
                                    else "status"
                                )
                                item = next(
                                    index.graph.query(f"<{source}> <{CWE + prop}> ?v"),
                                    None,
                                )
                                hits += bool(item and item["v"].lower() == v.lower())
                        result += f" supporting fields={hits}"
                if is_cve and action == "S":
                    linked = next(
                        ontology.graph.query(f"<{uri(match)}> <{VOCAB}hasCWE> ?class"),
                        None,
                    )
                    result += " taxonomy=" + str(int(bool(linked)))
                return (
                    "alternative "
                    + result
                    + " original "
                    + check(index.graph, uri(q), action)
                )

            options = {
                "A": "use confirmed normalized ID"
                if is_cve
                else "catalog entry with matching name"
            }
            if q:
                options["B"] = "prefer original ID"
            options["N"] = "abstain if neither is supported"
            answers = {"A": uri(match), "B": uri(q), "N": ""}
            result = review(
                session,
                "cea",
                [i, j],
                question,
                uri(initial),
                retry,
                lambda: options,
                lambda: answers,
                dict(
                    proposal_steps=plan,
                    context=context,
                    alternatives=[uri(q), uri(match)],
                ),
            )
            final = result.removeprefix(SUBJECT) if is_cve else result
        for dest, value in [(before, initial), (output, final)]:
            if value:
                dest["cea"].append(
                    [
                        i,
                        j,
                        uri(value),
                        value
                        if is_cve
                        else value.split("/")[-1] + " applicable platform",
                    ]
                )
    return plan
