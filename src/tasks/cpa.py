"""Семантические подсказки для сопоставления с именами из RDF."""


def semantic(header, profile, family, task, subject):
    if subject and task == "cta" and profile.startswith("linked "):
        return profile.removeprefix("linked ")
    if (
        subject
        and task == "cta"
        and (
            profile in ("number", "CVE")
            or header == "CWE-ID"
            or family == "CVE"
            and header == "Name"
        )
    ):
        return family
    if profile == "Reference" and header.lower() in ("links", "references", "urls"):
        return profile
    if header.casefold() == "related attack patterns":
        return "CAPEC"
    return header
