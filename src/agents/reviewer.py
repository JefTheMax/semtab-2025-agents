"""Точечная повторная проверка. Идентификаторы извлекаются только программно."""


def review(session, task, coords, question, initial, probe, choices, answers, evidence):
    action = session.loop("reviewer", question, probe, choices)
    final = answers()[action]
    session.record(
        task, coords, initial, final, choices()[action], session.steps, **evidence
    )
    return final
