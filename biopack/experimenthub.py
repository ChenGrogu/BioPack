"""Resolve public ExperimentHub accessions against a pinned metadata snapshot.

EH accession numbers and /fetch IDs are different namespaces. Identity comes
from the read-only catalogue and explicit scientific/resource expectations.
"""
from pathlib import Path
import re
import sqlite3
from biopack.common import require,sha256


def resolve_resource(database, accession, *, expected_path, expected_class, expected_species):
    database=Path(database).resolve()
    require(database.is_file(),'E_ASSET','ExperimentHub metadata snapshot missing')
    require(re.fullmatch(r'EH[0-9]+',accession) is not None,'E_ASSET','Invalid ExperimentHub accession')
    with sqlite3.connect(database.as_uri()+'?mode=ro',uri=True) as connection:
        connection.row_factory=sqlite3.Row
        rows=connection.execute('''SELECT r.ah_id,r.title,r.species,r.genome,r.rdatadateremoved,
            p.id AS fetch_id,p.rdatapath,p.rdataclass FROM resources r JOIN rdatapaths p
            ON r.id=p.resource_id WHERE r.ah_id=?''',(accession,)).fetchall()
    require(len(rows)==1,'E_ASSET','Missing or ambiguous ExperimentHub accession')
    row=dict(rows[0])
    require(row['rdatadateremoved'] is None,'E_ASSET','ExperimentHub resource has been removed')
    require((row['rdatapath'],row['rdataclass'],row['species'])==
            (expected_path,expected_class,expected_species),'E_ASSET_IDENTITY','Catalogue resource differs from declared identity')
    require(isinstance(row['fetch_id'],int) and row['fetch_id']>0,'E_ASSET','Invalid catalogue fetch ID')
    return {**row,'source_url':f"https://experimenthub.bioconductor.org/fetch/{row['fetch_id']}",
            'catalog_path':str(database),'catalog_sha256':sha256(database)}
