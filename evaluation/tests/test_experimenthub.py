import sqlite3
import pytest
from biopack.experimenthub import resolve_resource
from biopack.common import BioPackError,sha256


def database(path):
    with sqlite3.connect(path) as c:
        c.executescript('CREATE TABLE resources(id INTEGER,ah_id TEXT,title TEXT,species TEXT,genome TEXT,rdatadateremoved TEXT); CREATE TABLE rdatapaths(id INTEGER,resource_id INTEGER,rdatapath TEXT,rdataclass TEXT);')
        c.execute('INSERT INTO resources VALUES(1,?,?,?,?,?)',('EH2693','coldata','Homo sapiens','hg19',None))
        c.execute('INSERT INTO rdatapaths VALUES(2709,1,?,?)',('study/coldata.rds','DataFrame'))
    return path


def resolve(path,**overrides):
    return resolve_resource(path,'EH2693',**({'expected_path':'study/coldata.rds','expected_class':'DataFrame','expected_species':'Homo sapiens'}|overrides))


def test_fetch_id_is_separate_namespace_and_catalog_read_only(tmp_path):
    path=database(tmp_path/'metadata.sqlite');before=sha256(path)
    r=resolve(path)
    assert r['source_url'].endswith('/2709') and r['ah_id']=='EH2693'
    assert sha256(path)==before==r['catalog_sha256']


@pytest.mark.parametrize('key,value',[('expected_path','other.rds'),('expected_class','matrix'),('expected_species','Mus musculus')])
def test_rejects_wrong_scientific_asset(tmp_path,key,value):
    with pytest.raises(BioPackError) as exc:resolve(database(tmp_path/'metadata.sqlite'),**{key:value})
    assert exc.value.code=='E_ASSET_IDENTITY'


@pytest.mark.parametrize('case',['removed','ambiguous','missing'])
def test_rejects_unavailable_or_ambiguous(tmp_path,case):
    path=database(tmp_path/'metadata.sqlite')
    with sqlite3.connect(path) as c:
        if case=='removed':c.execute("UPDATE resources SET rdatadateremoved='2024-01-01'")
        if case=='ambiguous':c.execute("INSERT INTO rdatapaths VALUES(2710,1,'other','DataFrame')")
        if case=='missing':c.execute('DELETE FROM resources')
    with pytest.raises(BioPackError):resolve(path)
