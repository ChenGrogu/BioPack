"""Read-only relation queries: provenance, limits, isolation and corruption."""
import sqlite3
import pytest
from biopack.common import BioPackError,read_json,write_json
from biopack.packaging.evidence import build_index,related_records


def fixture(folder):
    source={'sources':[{'source_id':'repo','status':'resolved','kind':'repository','commit':'a'*40,
                        'evidence':[{'file':'api.py','text':'def qc(counts): pass'}]}]}
    cap={'capability_id':'qc','source_ids':['repo'],'status':'matched','contract_id':'cell_qc/rna_counts@1.0.0',
         'environment':{'python':'3.11'},'required_assets':[{'name':'reference','sha256':'b'*64}]}
    build_index(source,folder,{'capabilities':[cap]}, {'capabilities':{'qc':{'status':'blocked','attempts':[]}}})


def test_relationships_preserve_claims_and_do_not_invent_images(tmp_path):
    fixture(tmp_path);before=(tmp_path/'evidence.sqlite3').read_bytes()
    result=related_records(tmp_path,'capability:qc',depth=2)
    assert result['integrity']=='checksum_verified'
    assert {'implemented_by','proposes_contract','requires_asset','declares_environment','has_validation_record'} <= {e['relation'] for e in result['edges']}
    assert not any(n['kind']=='image' for n in result['nodes'])
    assert next(n for n in result['nodes'] if n['kind']=='validation_record')['body']['status']=='blocked'
    assert (tmp_path/'evidence.sqlite3').read_bytes()==before


def test_relationship_limits_and_unknown_nodes(tmp_path):
    fixture(tmp_path)
    result=related_records(tmp_path,'capability:qc',depth=3,limit=2)
    assert len(result['nodes'])==2 and result['truncated']
    with pytest.raises(BioPackError,match='Unknown relationship node'):related_records(tmp_path,'capability:absent')
    with pytest.raises(BioPackError):related_records(tmp_path,'capability:qc',depth=4)


def test_changed_relation_receipt_is_rejected(tmp_path):
    fixture(tmp_path)
    with sqlite3.connect(tmp_path/'evidence.sqlite3') as db:
        db.execute("UPDATE edges SET evidence='{}' WHERE relation='has_validation_record'")
    with pytest.raises(BioPackError,match='checksum'):related_records(tmp_path,'capability:qc')


def test_legacy_graph_is_readable_without_promoting_integrity(tmp_path):
    fixture(tmp_path)
    with sqlite3.connect(tmp_path/'evidence.sqlite3') as db:db.execute("DELETE FROM metadata WHERE key='graph_sha256'")
    summary=read_json(tmp_path/'evidence-index.json');summary.pop('graph_sha256');write_json(tmp_path/'evidence-index.json',summary)
    assert related_records(tmp_path,'capability:qc')['integrity']=='legacy_graph_checksum_not_recorded'


def test_removing_checksum_does_not_downgrade_new_graph_to_legacy(tmp_path):
    fixture(tmp_path)
    with sqlite3.connect(tmp_path/'evidence.sqlite3') as db:db.execute("DELETE FROM metadata WHERE key='graph_sha256'")
    with pytest.raises(BioPackError,match='receipt missing'):related_records(tmp_path,'capability:qc')


def test_relation_api_is_authenticated_job_scoped_and_read_only(tmp_path):
    from fastapi.testclient import TestClient
    from biopack.web.app import create_app
    app=create_app(tmp_path/'web',token='test-only',start_worker=False)
    job=app.state.store.create({'mode':'classify','goal':'relation test'});other=app.state.store.create({'mode':'classify'})
    fixture(app.state.store.root/'jobs'/job['id']/'output')
    url='/api/jobs/'+job['id']+'/relations'
    with TestClient(app) as client:
        assert client.get(url,params={'node':'capability:qc'}).status_code==401
        headers={'Authorization':'Bearer test-only'}
        reply=client.get(url,params={'node':'capability:qc'},headers=headers)
        assert reply.status_code==200 and reply.json()['root']=='capability:qc'
        assert client.get('/api/jobs/'+other['id']+'/relations',params={'node':'capability:qc'},headers=headers).status_code==404
        assert len(app.state.store.list())==2
