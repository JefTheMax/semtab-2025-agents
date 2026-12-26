import re

from rapidfuzz import fuzz


def field(header, choices):
    def key(s):
        s = re.sub("[^a-z]", "", s.lower()).removeprefix("has")
        return (
            s.replace("weaknessabstraction", "abstraction")
            .replace("cweid", "cwe")
            .replace("ies", "y")
            .removesuffix("s")
        )

    def score(name):
        return fuzz.ratio(key(header), key(name)) + int(name.startswith("has"))

    label = max(sorted(choices), key=score)
    return (choices[label], label) if score(label) >= 70 else ("", "")


def classify(header, index):
    return field(header, index.fields["cta"])
