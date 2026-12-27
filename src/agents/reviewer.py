"""Независимая проверка с перестановкой, без доступа к эталонным ответам."""

from hashlib import sha256
from random import Random


def review(session, task, coords, question, initial, probe, choices, answers, evidence):
    candidates = choices().copy()
    values = answers().copy()
    if "N" not in candidates:
        candidates["N"] = "abstain if unsupported"
        values["N"] = "NIL" if session.folder.name == "mammotab" else ""
    if getattr(session, "rules_only", False):
        return values[next(iter(candidates))]
    # Пустой список после расширения поиска. Не имитируем выбор из одного ответа.
    if len(candidates) == 1:
        session.record(
            task,
            coords,
            initial,
            values["N"],
            "no compatible graph term",
            [],
            **evidence,
            verified=False,
        )
        return values["N"]
    order = list(candidates)
    seed = sha256(
        str((session.model.cfg["seed"], session.table, task, coords)).encode()
    ).digest()
    Random(seed).shuffle(order)

    def menu(keys):
        return {k: candidates[v] for k, v in zip("ABCD", keys)}

    a = session.loop("reviewer", question, probe, lambda: menu(order))
    chain = session.steps.copy()
    # Вторая попытка получает те же наблюдения, без первого ответа.
    rotated = order[1:] + order[:1]
    b = session.ask("reviewer", session.observation, menu(rotated))
    x = order["ABCD".index(a)]
    y = rotated["ABCD".index(b)]
    agree = values[x] == values[y]
    final = values[x] if agree else initial
    reason = candidates[x] if agree else "order disagreement: preserve proposal"
    repeated = session.steps[-1]
    if not agree:
        fact = probe("S")
        evidence["extra_sparql"] = fact
        if (
            not initial
            and evidence.get("graph_choice")
            and evidence["graph_choice"] in (values[x], values[y])
        ):
            final = evidence["graph_choice"]
            reason = "unique compatible term with observed graph instances"
        if len(evidence.get("typed", [])) == 1:
            supported = evidence["typed"][0]
            if supported in (values[x], values[y]) and supported != initial:
                chosen = next(
                    row for row in evidence["alternatives"] if row[0] == supported
                )
                if chosen[1] >= 95 and chosen[2] >= 106:
                    final = supported
                    reason = "SPARQL type and column consensus"
        if task == "cea" and "strong" in evidence and not evidence["original"]:
            proof = (
                question
                + " SPARQL "
                + fact
                + ". Compare the candidate with the row. Scores are percentages. "
                "Accept an exact title or a near-exact description with supporting metadata. "
                "For a repaired code require sequence support. Reject a type-only match. "
                "Sequence or independent corroboration=" + str(evidence["independent"])
            )
            verdict = session.ask(
                "reviewer",
                proof,
                dict(A="accept supported match", B="reject unsupported match"),
            )
            evidence["tie_break"] = session.steps[-1]
            evidence["verdict"] = verdict
            confirmed = verdict == "A" and evidence["independent"]
            final = (
                values["A"]
                if confirmed and evidence["strong"] and "typed=1" in fact
                else ""
            )
            reason = (
                "supported independent evidence" if final else "insufficient evidence"
            )
    if (
        task == "cta"
        and not final
        and evidence.get("graph_choice")
        and len(evidence["alternatives"]) == 1
    ):
        final = evidence["graph_choice"]
        reason = "single schema match confirmed by instances"
    if (
        evidence.get("override")
        and evidence["signals"]["margin"] >= 45
        and "A" in (x, y)
        and "typed=1" in probe("S")
    ):
        final = values["A"]
        reason = "catalog evidence margin and reviewer support"
    if not agree and "typed" in evidence:
        ranked = evidence["alternatives"]
        best, sim, score = ranked[0]
        if (
            sim >= 95
            and score >= 108
            and (len(ranked) == 1 or score - ranked[1][2] >= 8)
            and best in (values[x], values[y])
        ):
            final = best
            reason = "context score margin after disagreement"
    if evidence.get("preserve_key"):
        final = evidence["original"]
        reason = "retain exact key without two independent contradictory fields"
    if evidence.get("strong") is False and not evidence.get("original"):
        final = ""
        reason = "weak match without independent evidence"
    session.record(
        task,
        coords,
        initial,
        final,
        reason,
        chain,
        **evidence,
        verified=True,
        order="".join(order),
        repeat=repeated,
        votes=[x, y],
        stable=agree,
    )
    return final
