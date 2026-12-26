from src.tasks.cta import field


def relation(header, index):
    if header.casefold() == "related attack patterns":
        header = "CAPEC"
    return field(header, index.fields["cpa"])
