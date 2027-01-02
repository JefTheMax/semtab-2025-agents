"""Вывод CTA/CPA по действительной схеме, контексту и профилям значений."""

import re
from functools import lru_cache

from rapidfuzz import fuzz

from scripts.cve_index import DCT, VOCAB
from scripts.taxonomy import DOMAIN, RANGE
from src.agents.reviewer import review
from src.tasks.cta import scores, shape
from src.tools.properties import properties
from src.tools.sparql import CWE, TYPE


class Ontology:
    def __init__(self, graph):
        self.graph = graph
        self.fields = {f: {"cta": {}, "cpa": {}} for f in ["CWE", "CVE"]}
        for r in graph.query(f"?uri <{TYPE}> ?kind"):
            kind = r["kind"].split("#")[-1]
            if kind not in ("Class", "DatatypeProperty", "ObjectProperty"):
                continue
            uri = r["uri"]
            family = (
                "CWE"
                if uri.startswith(CWE)
                else "CVE"
                if uri.startswith(VOCAB) or uri == DCT + "description"
                else None
            )
            if family:
                task = "cta" if kind == "Class" else "cpa"
                self.fields[family][task][uri.split("#")[-1].split("/")[-1]] = uri

        # Значение в строке и её ключ должны совпасть с одним субъектом.
        self.values = {}
        for r in graph.query("?s ?p ?v . FILTER(isLiteral(?v))"):
            if r["p"].startswith(CWE) and len(r["v"]) > 2:
                self.values.setdefault(
                    (r["s"].split("-")[-1], r["v"].casefold()), set()
                ).add(r["p"])

    @lru_cache(None)
    def check(self, uri, task, family):
        facts = properties(self.graph, uri)
        domain = {r["value"] for r in facts if r["property"] == DOMAIN}
        ranges = {r["value"].split("#")[-1] for r in facts if r["property"] == RANGE}
        predicate = f"<{TYPE}> <{uri}>" if task == "cta" else f"<{uri}> ?value"
        observed = next(self.graph.query("?s " + predicate + " ."), None) is not None
        root = (CWE if family == "CWE" else VOCAB) + family
        ok = bool(facts) and (not domain or root in domain)
        return ok, observed, ",".join(sorted(ranges)) or "-"


def canonical(cls):
    return {"AplicablePlatform": "ApplicablePlatform"}.get(cls, cls)


def compatible(ontology, uri, family, cls):
    allowed, _, ranges = ontology.check(uri, "cpa", family)
    if not allowed:
        return False
    if not cls:
        return True
    return canonical(cls) in {canonical(x) for x in ranges.split(",")}


def annotate(session, ont, t, family, output, before, *, initial_only=False):
    headers = t["headers"]
    for j, h in enumerate(headers):
        values = [r[j] for r in t["rows"] if j < len(r)]
        profile = shape(h, values, family)
        if j == 0 and family == "CWE" and h == "Name" and output["cea"]:
            # Таблица без числового ключа. Выводим класс субъекта через
            # обратную связь уже найденных платформ с каталогом.
            types = []
            for _, _, uri, _ in output["cea"][:10]:
                result = next(
                    ont.graph.query(
                        f"?s <{CWE}hasApplicablePlatform> <{uri}> . ?s <{TYPE}> ?type ."
                    ),
                    None,
                )
                if result:
                    types.append(result["type"].split("#")[-1])
            if types and len(set(types)) == 1:
                profile = "linked " + types[0]
        support = set()
        if family == "CWE" and j:
            for row in t["rows"][:40]:
                if j < len(row):
                    support.update(ont.values.get((row[0], row[j].casefold()), set()))
        inferred = ""
        for task in ("cta", "cpa") if j else ("cta",):
            coords = [j] if task == "cta" else [0, j]
            question = (
                f"{task} {family} subject {headers[0]} field {h} values {profile}"
            )
            fields = ont.fields[family][task]
            pool = scores(h, profile, family, fields, task, j == 0)

            def plain(name):
                return (
                    re.sub("[^a-z]", "", name.lower())
                    .removeprefix("has")
                    .removesuffix("s")
                )

            lexical = sorted(
                [
                    (round(fuzz.ratio(plain(h), plain(n))), n, u)
                    for n, u in fields.items()
                ],
                reverse=True,
            )

            def adjust(s, n, u):
                _, observed, rng = ont.check(u, task, family)
                return (
                    s
                    + 12 * (u in support)
                    + 4 * observed
                    + 8 * bool(inferred and inferred in rng.split(","))
                )

            pool = sorted([(adjust(s, n, u), n, u) for s, n, u in pool], reverse=True)

            # Строгий первый проход и более широкий повторный поиск.
            def admissible(u):
                if task == "cpa":
                    return compatible(ont, u, family, inferred)
                return ont.check(u, task, family)[0]

            # Варианты одного класса не должны конкурировать в меню.
            if task == "cta" and any(n == "ApplicablePlatform" for _, n, _ in pool):
                pool = [r for r in pool if r[1] != "AplicablePlatform"]
                lexical = [r for r in lexical if r[1] != "AplicablePlatform"]

            def candidates(retry):
                return [
                    (s, n, u)
                    for s, n, u in (pool if retry else lexical)
                    if s >= (75 if retry else 94) and admissible(u)
                ][:3]

            def options(retry):
                rows = candidates(retry)
                options = {k: f"{n} {s}" for k, (s, n, u) in zip("ABC", rows)}
                # При отсутствии согласованного кандидата явно воздерживаемся.
                options["N"] = "abstain if incompatible"
                return options

            def answers(retry):
                return dict(
                    N="", **{k: u for k, (_, _, u) in zip("ABC", candidates(retry))}
                )

            checking = False

            def probe(action):
                found = []
                for s, n, u in (pool if checking else lexical)[:3]:
                    if action == "L":
                        found.append(f"{n} {s}")
                    elif action == "P":
                        facts = properties(ont.graph, u)
                        dom = [
                            x["value"].split("#")[-1]
                            for x in facts
                            if x["property"] == DOMAIN
                        ]
                        found.append(n + " domain " + ("/".join(sorted(dom)) or "open"))
                    else:
                        ok, obs, rng = ont.check(u, task, family)
                        found.append(
                            f"{n} domainOK={int(ok)} instance={int(obs)} range={rng}"
                        )
                return ", ".join(found)

            if not candidates(False):
                initial = ""
                steps = []
            else:
                initial = answers(False)[
                    session.loop("annotator", question, probe, lambda: options(False))
                ]
                steps = session.steps
            if initial_only:
                if initial:
                    output[task].append(
                        [*coords, initial, initial.split("#")[-1].split("/")[-1]]
                    )
                if task == "cta":
                    inferred = initial.split("#")[-1]
                continue
            checking = True

            # Дополнительная проверка совместимости с источником, диапазоном и экземплярами.
            # Подкрепление для разрешения спора. Выбирается только один совместимый
            # термин, подтверждённый фактами, а не просто схожий по написанию.
            retry_pool = candidates(True)
            supported = [
                u
                for s, n, u in retry_pool
                if s >= 100 and ont.check(u, task, family)[1]
            ]
            graph_choice = supported[0] if len(supported) == 1 else ""
            final = review(
                session,
                task,
                coords,
                question
                + " value matches "
                + ",".join(sorted(x.split("#")[-1] for x in support))
                + " target class "
                + inferred
                + " retry "
                + probe("S"),
                initial,
                probe,
                lambda: options(True),
                lambda: answers(True),
                dict(
                    proposal_steps=steps,
                    graph_choice=graph_choice,
                    profile=profile,
                    field=h,
                    alternatives=list(answers(True).values())[1:],
                ),
            )
            if task == "cpa" and final and not compatible(ont, final, family, inferred):
                raise ValueError((t["name"], j, inferred, final))
            if task == "cta" and final:
                inferred = final.split("#")[-1]
            for dest, uri in [(before, initial), (output, final)]:
                if uri:
                    dest[task].append([*coords, uri, uri.split("#")[-1].split("/")[-1]])
