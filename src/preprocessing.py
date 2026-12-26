import html
import re
import unicodedata


def clean(value):
    text = unicodedata.normalize("NFKC", html.unescape(str(value)))
    text = re.sub(r"<[^>]{1,80}>|\[\d+\]", " ", text)
    return " ".join(text.split()).strip(" |")


def prepare(name, headers, rows, secu=False):
    headers = [clean(v) for v in headers]
    out = []
    for row in rows:
        values = [clean(v) for v in row]
        if secu and values and headers[0].lower().startswith("cwe"):
            v = re.sub(r"[^a-zA-Z0-9]", "", values[0])
            if v.isdecimal():
                values[0] = v
        out.append(values)
    return dict(name=name, headers=headers, rows=out)


def spelling_dictionary():
    """Справочник терминов из открытого каталога CWE, без эталонных координат."""
    import zipfile
    from pathlib import Path
    from xml.etree import ElementTree as ET

    p = Path("graphs/sepses/cwe.zip")
    with zipfile.ZipFile(p) as z:
        root = ET.fromstring(z.read(z.namelist()[0]))
    return sorted({e.get("Name") for e in root.findall("./{*}Weaknesses/{*}Weakness")})


def fix_spelling(table, dictionary):
    from rapidfuzz import fuzz, process

    if "Name" not in table["headers"] or "Votes" in table["headers"]:
        return 0
    column = table["headers"].index("Name")
    changes = 0
    for row in table["rows"]:
        if len(row) <= column or len(row[column]) < 10:
            continue
        text = row[column]
        # Не менять короткие строки и неоднозначные результаты.
        clean_name = re.sub(r"[!@#$%^*?|]", "", text)
        if clean_name in dictionary:
            value = clean_name
        else:
            candidates = process.extract(
                clean_name, dictionary, scorer=fuzz.ratio, limit=2, score_cutoff=88
            )
            if (
                not candidates
                or candidates[0][1] < 94
                or (len(candidates) > 1 and candidates[0][1] - candidates[1][1] < 4)
            ):
                continue
            value = candidates[0][0]
        if value != text:
            row[column] = value
            changes += 1
    return changes
