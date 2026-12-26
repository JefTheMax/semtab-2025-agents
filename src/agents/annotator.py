def plan(model, table):
    rows = table["rows"]
    if table["headers"][0].lower().startswith("cwe"):
        sample = (
            "CWE-ID: "
            + ", ".join(r[0][:10] or "?" for r in rows[:10])
            + " | "
            + " | ".join(rows[0][1:])[:75]
        )
        return model.choose("weakness", sample, "DI")
    sample = "\n".join(" | ".join(v[:28] for v in r[:5])[:85] for r in rows[:2])
    return model.choose("annotator", sample, "CPGSO")
