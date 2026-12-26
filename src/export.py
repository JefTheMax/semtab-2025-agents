import csv
from pathlib import Path

HEADERS = {
    "cea": ["table", "row", "column", "entity_id", "entity_name"],
    "cta": ["table", "column", "class_id", "class_name"],
    "cpa": ["table", "source", "target", "property_id", "property_name"],
}


def export(folder, task, rows):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / (task + ".csv")).open("w", encoding="utf8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(HEADERS[task])
        for r in rows:
            if len(r) != len(HEADERS[task]) or min(r[1:-2]) < 0:
                raise ValueError(r)
            if task == "cpa" and (r[1] != 0 or r[2] < 1):
                raise ValueError(r)
            writer.writerow([*r[:-1], r[-1].replace(chr(8212), chr(8211))])
