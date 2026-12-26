from pathlib import Path

from pyoxigraph import RdfFormat, Store

CWE = "http://w3id.org/sepses/vocab/ref/cwe#"
TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
LABEL = "http://www.w3.org/2000/01/rdf-schema#label"
WD = "http://www.wikidata.org/entity/"
DESC = "http://schema.org/description"
ALT = "http://www.w3.org/2004/02/skos/core#altLabel"


class LocalGraph:
    def __init__(self, folder):
        self.store = Store()
        self.store.load(path=Path(folder) / "local.nq", format=RdfFormat.N_QUADS)

    def query(self, body):
        result = self.store.query("SELECT * WHERE { " + body + " }")
        for row in result:
            yield {
                key.value: row[key].value
                for key in result.variables
                if row[key] is not None
            }
