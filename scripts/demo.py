"""Короткая демонстрация опубликованного эксперимента без сервера."""

import json

from scripts.validation import M, R, W, read


def main():
    trials = json.loads((R / "experiments.json").read_text())
    trials["secu_wiki_cea"] = json.loads((W / "metrics.json").read_text())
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
    for kind in ("fixed", "regressed"):
        row = next((r for r in read(M / "changes.csv") if r["effect"] == kind), None)
        if row:
            t = row["table"]
            i = int(row["row"])
            j = int(row["column"])
            v = json.loads(
                (R.parent / "data/prepared/population" / (t + ".json")).read_text(
                    "utf8"
                )
            )["rows"][i][j]
            print(t, i, j, v, row["before"], "->", row["after"], "эталон", row["gold"])


if __name__ == "__main__":
    main()
