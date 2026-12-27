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
    names = {e.get("Name") for e in root.findall("./{*}Weaknesses/{*}Weakness")}
    with zipfile.ZipFile(p.with_name("cwe-2025.zip")) as z:
        historic = ET.fromstring(z.read(z.namelist()[0]))
    names.update(e.get("Name") for e in historic.findall("./{*}Weaknesses/{*}Weakness"))
    return sorted(names)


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
        if text in dictionary:
            continue
        if clean_name in dictionary:
            value = clean_name
        else:
            candidates = process.extract(
                clean_name, dictionary, scorer=fuzz.ratio, limit=2, score_cutoff=88
            )
            if (
                not candidates
                or candidates[0][1] < 96
                or (len(candidates) > 1 and candidates[0][1] - candidates[1][1] < 4)
            ):
                continue
            value = candidates[0][0]
        if value != text:
            row[column] = value
            changes += 1
    return changes


from collections import Counter
from functools import lru_cache


@lru_cache(1)
def vocab():
    from pathlib import Path

    return set(Path("graphs/sepses/cve/ids.txt").read_text().splitlines())


def clean_record(table, dictionary):
    """Только однозначные исправления. Не создавать коды по соседним номерам."""
    from rapidfuzz import fuzz, process

    from src.tools.search import norm

    counts = Counter()
    columns = table["headers"]
    cve = "Votes" in columns
    names = {}
    if not cve:
        for term in dictionary:
            key = tuple(sorted(norm(term).split()))
            names[key] = term if key not in names else None
    categories = {
        "Status": [
            "Draft",
            "Stable",
            "Deprecated",
            "Incomplete",
            "Obsolete",
            "Candidate",
            "Entry",
            "Reserved",
            "Rejected",
        ],
        "Weakness Abstraction": ["Base", "Variant", "Class", "Pillar", "Compound"],
    }
    for row in table["rows"]:
        if cve and row:
            code = re.fullmatch(
                r"CVE(\d{4})(\d{4,})", re.sub("[^A-Z0-9]", "", row[0].upper())
            )
            if code:
                value = f"CVE-{code[1]}-{code[2]}"
                if value != row[0] and value in vocab():
                    row[0] = value
                    counts["identifier"] += 1
        for j, (h, v) in enumerate(zip(columns, row)):
            if not v:
                continue
            if h in (
                "Description",
                "Extended Description",
                "Name",
                "Notes",
                "Comments",
            ):
                clean_text = re.sub(
                    r"[\u200b-\u200d\ufeff\ufffd]|[!@#$%^*?|]{3,}", "", v
                ).strip()
                if v != clean_text and clean_text:
                    row[j] = v = clean_text
                    counts["noise"] += 1
            if h == "Name" and not cve and len(v) > 10:
                name = names.get(tuple(sorted(norm(v).split())))
                if name and name != v:
                    row[j] = name
                    counts["word_order_or_case"] += 1
            if h in categories and len(v) >= 4 and v not in categories[h]:
                candidates = process.extract(
                    v.casefold(),
                    [s.casefold() for s in categories[h]],
                    scorer=fuzz.ratio,
                    limit=2,
                )
                if candidates[0][1] >= 85 and candidates[0][1] - candidates[1][1] > 12:
                    row[j] = categories[h][candidates[0][2]]
                    counts["category"] += 1
    counts["spelling"] = fix_spelling(table, dictionary)
    return counts


def record_changes(track, table, original):
    """Полные значения остаются на компьютере. В Git попадает лишь статистика."""
    import json
    from pathlib import Path

    dest = Path("data/cleaning", track)
    dest.mkdir(parents=True, exist_ok=True)
    changes = []
    for i, (before, after) in enumerate(zip(original, table["rows"], strict=True)):
        for j, (x, y) in enumerate(zip(before, after, strict=True)):
            if x != y:
                changes.append([i, j, x, y])
    (dest / (table["name"] + ".json")).write_text(
        json.dumps(changes, ensure_ascii=False), encoding="utf8"
    )
    return len(changes)
