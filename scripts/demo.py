"""Короткая демонстрация опубликованного эксперимента без сервера."""

import json

from scripts.validation import R, read


def main():
    trials = json.loads((R / "final.json").read_text())
    M = R / "complete"
    print("Сохранённые результаты. Модель не запускается.")
    print(
        "Таблиц MammoTab",
        len(read(M / "sample_validation.csv")),
        "Secu-Table",
        len(read(R / "secu_table/all_tables_coverage.csv")),
    )
    for k, x in trials.items():
        if k in ("development", "holdout"):
            continue
        print(
            k,
            "F1 %.4f -> %.4f" % (x["before"]["f1"], x["after"]["f1"]),
            "+",
            x["fixed"],
            "-",
            x["regressed"],
        )
    m = trials["mammotab_complete"]
    print("MammoTab: аннотатор %.4f, проверяющий %.4f, точные совпадения %.4f, итог %.4f" %
          tuple(m[k]["f1"] for k in ("before", "reviewer", "exact", "after")))
    check = m["splits"]["check"]
    print("Вне разработки, 350 таблиц. Верно до и после:",
          check["before"]["correct"], check["after"]["correct"])
    for kind in ("fixed", "regressed"):
        row = next((r for r in read(M / "changes.csv") if r["effect"] == kind), None)
        if row:
            t = row["table"]
            i = int(row["row"])
            j = int(row["column"])
            v = json.loads(
                (R.parent / "data/prepared/complete" / (t + ".json")).read_text("utf8")
            )["rows"][i][j]
            print(t, i, j, v, row["before"], "->", row["after"], "эталон", row["gold"])


if __name__ == "__main__":
    main()
