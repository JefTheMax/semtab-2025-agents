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
    # При единственном кандидате и разногласии запрашиваем ещё одну проверку
    # его типа и доказательств. Для конфликтов двух сущностей сохраняем исходную.
    if not agree and task == "cea" and len(candidates) == 2 and not initial:
        fact = probe("S")
        proof = (
            question
            + " SPARQL: "
            + fact
            + ". The ID cell is missing or noisy. Does the catalog support the only candidate "
            + candidates["A"]
            + "?"
        )
        verdict = session.ask(
            "reviewer",
            proof,
            dict(Y="yes, supported", U="unknown", F="no, contradicted"),
        )
        evidence["tie_break"] = session.steps[-1]
        if verdict == "Y":
            final = values["A"]
            reason = "corroborated by repeat graph check"
        else:
            reason = "no independent confirmation"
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
