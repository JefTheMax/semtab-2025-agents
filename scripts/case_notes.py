"""Report cases from published predictions. Gold is used for diagnosis only."""

import csv
import json

from scripts.complete_sample import ROOT


def short(text, size=52):
    value = " ".join(text.split()).replace(chr(8212), "–")
    return value if len(value) <= size else value[: size - 1] + "…"


def examples():
    with (ROOT / "errors_after.csv").open(encoding="utf8") as f:
        errors = {
            (r["table"], int(r["row"]), int(r["column"])): r for r in csv.DictReader(f)
        }
    notes = {}
    with (ROOT / "reviews.jsonl").open(encoding="utf8") as f:
        for r in map(json.loads, f):
            t, i, j = r["table"], *r["coords"]
            err = errors.get((t, i, j))
            if not err or not r["value"] or not r["context"]:
                continue
            r["after"] = err["actual"]
            q = err["expected"]
            prefix = f"{t} [{i}, {j}]. «{short(r['value'], 34)}», рядом «{short(r['context'], 42)}». "
            if q == "NIL" and r["after"] != "NIL":
                notes.setdefault(
                    "link",
                    prefix
                    + f"Система выдала {r['after']} вместо NIL. Текстового совпадения недостаточно. Перед привязкой стоит подтвердить тип или связь с соседней сущностью.",
                )
            elif r["after"] == "NIL" and not r["candidates"]:
                notes.setdefault(
                    "nil",
                    prefix
                    + f"Получен NIL вместо {q}. Поиск не дал допустимого кандидата. Стоит расширить индекс альтернативными написаниями до проверки.",
                )
            elif r["after"] != "NIL" and q != "NIL" and len(r["candidates"]) > 1:
                notes.setdefault(
                    "wrong",
                    prefix
                    + f"Выбран {r['after']} вместо {q}. При нескольких вариантах стоит проверять связи с соседними значениями и учитывать разницу оценок.",
                )
            if len(notes) == 3:
                break
    return list(notes.values())
