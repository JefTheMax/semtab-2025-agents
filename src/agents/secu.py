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

    import re

    from rapidfuzz.fuzz import ratio

    fields = t["headers"]

    def field(row, key):
        return (
            row[fields.index(key)]
            if key in fields and fields.index(key) < len(row)
            else ""
        )

    samples = []
    for pos in sorted(set([0, len(rows) // 2, len(rows) - 1])) if rows else ():
        row = rows[pos]
        shape = (
            re.sub(r"\d+", "n", codes[pos])[:16]
            if is_cve
            else ("key" if exact[pos] else "missing")
        )
        samples.append(
            (shape or "empty")
            + " "
            + field(row, "Status")[:12]
            + " "
            + field(row, "Weakness Abstraction")[:12]
        )
    question += " sample rows " + " / ".join(samples)

    def probe(a):
        q = uri(next((v for v in exact if v), None))
        evidence = check(index.graph, q, a)
        if a == "L":
            evidence += f" coverage={rate * 10} percent band"
        if a == "S":
            evidence += " inspect " + (
                "catalog codes" if is_cve else "name and description"
            )
        return evidence

    strategies = {
        "E": "use exact IDs alone when coverage is complete",
        "D": "repair punctuation when incomplete"
        if is_cve
        else "use IDs and recover missing keys from matching names",
    }
    mode = session.loop("annotator", question, probe, lambda: strategies)
    plan = session.steps
    sampled = set()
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
        if is_cve:
            state = "exact" if q else "repair" if match else "no_candidate"
            if state not in sampled:
                sampled.add(state)

                def inspect(action):
                    return check(index.graph, uri(q or match), action)

                if q:
                    verdict = review(
                        session,
                        "cea",
                        [i, j],
                        "CEA CVE audited exact key. "
                        + context
                        + "; check catalog and type.",
                        uri(q),
                        inspect,
                        lambda: {"A": "keep exact catalog key"},
                        lambda: {"A": uri(q)},
                        dict(
                            sample=state,
                            original=uri(q),
                            alternatives=[uri(q)],
                            proposal_steps=plan,
                        ),
                    )
                    if not verdict and inspect("S") != "typed=1":
                        final = None
                    elif not verdict:
                        session.trace[-1].update(
                            after=uri(q), reason="exact catalog key confirmed by type"
                        )
                elif not match:
                    # Нет разрешённого кандидата. Проверяющий выполняет поиск по форме ключа.
                    def retry_key(action):
                        candidate = index.repair(codes[i])
                        return check(index.graph, uri(candidate), action)

                    session.loop(
                        "reviewer",
                        "CEA CVE no local candidate after normalization. " + context,
                        retry_key,
                        lambda: {"N": "leave unmatched"},
                    )
                    session.record(
                        "cea",
                        [i, j],
                        "",
                        "",
                        "no normalized catalog key",
                        session.steps.copy(),
                        sample=state,
                        alternatives=[],
                        verified=False,
                    )

        if match and match != q:
            support = True
            independent = bool(is_cve and consistent(normalized, i, match))
            override = False
            proof = {}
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

                name, desc = index.items[match]
                rawname = field(rows[i], "Name")
                similarity = round(ratio(norm(rawname), norm(name)))
                description = field(rows[i], "Description")
                ds = (
                    round(ratio(norm(description[:120]), norm(desc[:120])))
                    if description
                    else 0
                )
                clean_name = sorted(norm(rawname).split()) == sorted(norm(name).split())
                status = field(rows[i], "Status")
                level = field(rows[i], "Weakness Abstraction")
                row_support = 0
                from scripts.taxonomy import BASE

                def metadata(candidate):
                    if not candidate:
                        return 0
                    source = BASE + candidate.split("/")[-1]
                    hits = 0
                    for k, v in (("status", status), ("abstraction", level)):
                        if v:
                            item = next(
                                index.graph.query(f"<{source}> <{CWE + k}> ?v"), None
                            )
                            hits += int(bool(item and norm(v) == norm(item["v"])))
                    return hits

                row_support = metadata(match)
                old_support = metadata(q)
                # Перестановки слов и опечатки проверяем ещё и по описанию.
                from rapidfuzz.fuzz import token_sort_ratio

                title_words = round(token_sort_ratio(norm(rawname), norm(name)))
                corroborated = (
                    max(similarity, title_words) >= 80 and ds >= 70 and row_support == 2
                )
                proof = dict(
                    title=similarity,
                    words=title_words,
                    description=ds,
                    metadata=row_support,
                    key_metadata=old_support,
                )
                support = (
                    corroborated
                    or (title_words >= 94 and row_support == 2 and len(rawname) >= 20)
                    or (ds >= 91 and row_support == 2)
                    or clean_name
                    or ds >= 96
                    or (ds >= 90 and similarity >= 80 and row_support >= 1)
                    or (similarity >= 96 and len(rawname) >= 20)
                    or (similarity >= 92 and (ds >= 82 or row_support >= 1))
                )
                independent = (
                    corroborated
                    or (title_words >= 94 and row_support == 2 and len(rawname) >= 20)
                    or (ds >= 95 and row_support == 2)
                    or (clean_name and (ds >= 82 or row_support >= 1))
                    or (ds >= 92 and similarity >= 86)
                )
                override = bool(
                    q
                    and supports(q) == 0
                    and (
                        (ds >= 96 and similarity >= 90)
                        or ((clean_name or ds >= 98) and row_support > old_support)
                        or (clean_name and ds >= 80 and row_support >= old_support)
                    )
                )
                if q:
                    old_name, old_desc = index.items[q]
                    ot = round(
                        max(
                            ratio(norm(rawname), norm(old_name)),
                            token_sort_ratio(norm(rawname), norm(old_name)),
                        )
                    )
                    od = (
                        round(ratio(norm(description[:120]), norm(old_desc[:120])))
                        if description
                        else 0
                    )
                    new = max(similarity, title_words)
                    margin = new + ds + 10 * row_support - ot - od - 10 * old_support
                    proof.update(key_title=ot, key_description=od, margin=margin)
                    override = override or (
                        margin >= 45
                        and max(new, ds) >= 98
                        and row_support >= old_support
                        and row_support >= 1
                        and max(ot, od) < 85
                    )
                    context += f" original title score {ot} description score {od}"
                context += f" key metadata {old_support} title words {title_words} title similarity {similarity} description {ds} matching metadata {row_support} exact fields for alternative {supports(match)} original {supports(q)}"
                if q:
                    context += (
                        " original title "
                        + index.items[q][0][:38]
                        + " proposed "
                        + name[:38]
                    )
                elif not clean_name:
                    context += " input " + rawname[:24] + " proposed " + name[:24]
                if not support and not q:
                    initial = None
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
                    strong=support,
                    signals=proof,
                    override=override,
                    independent=independent,
                    preserve_key=bool(q and not override),
                    original=uri(q),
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
                        else next(index.graph.query(f"<{value}> <{LABEL}> ?label"))[
                            "label"
                        ],
                    ]
                )
    return plan
