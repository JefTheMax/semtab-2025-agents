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
