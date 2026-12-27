"""Неоценочная часть Secu-Table. Все исходные файлы читаются из локального архива."""

import csv
import io
import zipfile
from pathlib import Path

from src.preprocessing import prepare


def inputs():
    csv.field_size_limit(10000000)
    with zipfile.ZipFile("data/raw/secu_table/secutable.zip") as z:
        for name in sorted(z.namelist()):
            if "/test/tables/" not in name or not name.endswith(".csv"):
                continue
            with z.open(name) as fp:
                rows = csv.reader(io.TextIOWrapper(fp, encoding="utf-8-sig"))
                headers = next(rows)
                original = [r or [""] for r in rows]
                table = prepare(Path(name).stem, headers, original, True)
                table["original"] = original
                yield table
