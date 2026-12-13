"""Adversarial mapping, retrieval and real-file preflight checks; no container claims."""
import copy
from pathlib import Path
import sqlite3

import pytest
from biopack.common import ROOT, BioPackError, contract, read_json, sha256, write_json
from biopack.packaging.contracts import assess_mapping, attach_plans, obligations, preflight, verify_plan, verify_preflight
from biopack.packaging.evidence import build_index, capture, query_index, search_snapshot


def source_report():
    return {'sources': [{'source_id': 'method', 'kind': 'repository', 'status': 'resolved',
                        'original': 'fixture-repository', 'commit': 'a' * 40, 'requested_revision': '1.0',
                        'evidence': [{'file': 'api.py', 'text': 'def qc(counts):\n    """RNA molecule counts per cell. Returns object_id, total_counts, n_genes, keep; thresholds min_counts and min_genes."""\n'}]}]}


def capability():
    evidence = [{'source_id': 'method', 'file': 'api.py', 'quote': 'RNA molecule counts per cell.', 'supports': 'Synthetic test evidence, not a real method validation'}]
    return {'capability_id': 'qc', 'source_ids': ['method'], 'name': 'QC', 'status': 'matched',
            'entrypoint': 'qc', 'contract_id': 'cell_qc/rna_counts@1.0.0', 'rationale': 'Test fixture',
            'evidence': evidence, 'required_assets': [],
            'interface_mapping': {
                'inputs': [{'role': 'matrix', 'method_argument': 'counts', 'semantics': [
                    {'field': f, 'accepted_values': [v], 'evidence': copy.deepcopy(evidence)}
                    for f, v in [('modality', 'rna'), ('scale', 'raw_counts'), ('unit', 'molecule'), ('observation_unit', 'cell')]],
                    'transformations': [{'operation': 'select_declared_layer', 'reason': 'Use validator-selected layer without changing values', 'evidence': evidence}]}],
                'parameters': [{'parameter': p, 'method_argument': p, 'evidence': evidence} for p in ['min_counts', 'min_genes']],
                'outputs': [{'field': f, 'method_result': f, 'evidence': evidence} for f in ['object_id', 'total_counts', 'n_genes', 'keep']],
                'limitations': ['Synthetic evidence for software tests only']}}


def plan():
    assessment, value = assess_mapping(capability(), source_report())
    assert assessment['status'] == 'passed', assessment
    return value


def request_file(tmp_path):
    value = read_json(ROOT / 'examples/fixtures/qc.json')
    value['inputs']['matrix']['path'] = str(ROOT / 'examples/fixtures/rna.h5ad')
    path = tmp_path / 'request.json'; write_json(path, value)
    return path


def test_all_default_contract_references_resolve_without_treating_values_as_paths():
    from biopack.common import catalog
    for spec in catalog():
        assert obligations(spec)['schema_sha256']
    assert obligations(contract('cell_qc/rna_counts@1.0.0'))['inputs']['matrix']['semantics']['scale'] == ['raw_counts']


def test_wrong_scale_is_rejected_with_literal_evidence_still_present():
    cap = capability(); cap['interface_mapping']['inputs'][0]['semantics'][1]['accepted_values'] = ['log1p']
    result = attach_plans({'capabilities': [cap]}, source_report())['capabilities'][0]
    assert result['status'] == 'incompatible_profile'
    assert result['contract_assessment']['conflicts'][0]['field'] == 'matrix.scale'
    with pytest.raises(BioPackError, match='did not pass'): verify_plan(result['execution_plan'])


@pytest.mark.parametrize('part', ['semantics', 'parameters', 'outputs', 'transformations'])
def test_incomplete_mapping_is_not_promoted(part):
    cap = capability(); mapping = cap['interface_mapping']
    if part in ('semantics', 'transformations'): mapping['inputs'][0][part] = []
    else: mapping[part] = []
    assessment, _ = assess_mapping(cap, source_report())
    assert assessment['status'] == 'needs_evidence' and assessment['missing']


def test_mapping_cannot_borrow_unrelated_repository_evidence():
    report = source_report(); second = copy.deepcopy(report['sources'][0]); second['source_id'] = 'other'; report['sources'].append(second)
    cap = capability(); cap['interface_mapping']['inputs'][0]['semantics'][0]['evidence'][0]['source_id'] = 'other'
    with pytest.raises(BioPackError, match='unrelated'): assess_mapping(cap, report)


def test_mapping_cannot_use_fabricated_quote_or_new_required_public_argument():
    cap = capability(); cap['interface_mapping']['inputs'][0]['semantics'][0]['evidence'][0]['quote'] = 'fabricated requirement'
    with pytest.raises(BioPackError, match='not present'): assess_mapping(cap, source_report())
    cap = capability(); cap['interface_mapping']['parameters'].append({'parameter': 'extra_args', 'method_argument': 'shell', 'evidence': cap['evidence']})
    with pytest.raises(BioPackError, match='invents'): assess_mapping(cap, source_report())


def test_historical_mapping_status_is_not_fabricated():
    cap = capability(); del cap['interface_mapping']
    assessment, value = assess_mapping(cap, source_report())
    assert assessment['status'] == 'not_run' and value is None


def test_provisional_mapping_failure_does_not_discard_independent_valid_workflow():
    from biopack.packaging.planner import map_proposed_capability
    good=capability(); bad=capability(); bad['capability_id']='provisional'
    malformed=copy.deepcopy(bad['interface_mapping'])
    malformed['outputs'].append({'field':'invented','method_result':'value','evidence':bad['evidence']})
    class Model:
        config={'max_discovery_repairs':1}
        def ask(self,purpose,payload,schema):return copy.deepcopy(malformed)
    map_proposed_capability(Model(),bad,source_report(),source_report()['sources'])
    result=attach_plans({'capabilities':[good,bad]},source_report())
    assert good['status']=='matched' and good['contract_assessment']['status']=='passed'
    assert bad['status']=='ambiguous_profile' and 'execution_plan' not in bad
    assert len(bad['mapping_attempts'])==2
    assert all(x['error']['code']=='E_PLAN' for x in bad['mapping_attempts'])
    with pytest.raises(BioPackError,match='invents'):assess_mapping(bad,source_report())


def test_provisional_mapping_repair_still_checks_literal_evidence():
    from biopack.packaging.planner import map_proposed_capability
    cap=capability(); correct=copy.deepcopy(cap['interface_mapping'])
    malformed=copy.deepcopy(correct);malformed['outputs'][0]['evidence'][0]['quote']='invented quote'
    class Model:
        config={'max_discovery_repairs':1}
        calls=0
        def ask(self,purpose,payload,schema):
            self.calls+=1
            if self.calls==2:assert payload['validation_failure']['code']=='E_EVIDENCE'
            return copy.deepcopy(malformed if self.calls==1 else correct)
    map_proposed_capability(Model(),cap,source_report(),source_report()['sources'])
    assert cap['status']=='matched'
    assert [a['status'] for a in cap['mapping_attempts']]==['rejected','checked']
    assert assess_mapping(cap,source_report())[0]['status']=='passed'


def test_execution_plan_and_source_evidence_are_frozen():
    value = plan(); verify_plan(value, source_report())
    edited = copy.deepcopy(value); edited['mapping']['inputs'][0]['method_argument'] = 'normalized'
    with pytest.raises(BioPackError, match='plan changed'): verify_plan(edited)
    report = source_report(); report['sources'][0]['commit'] = 'b' * 40
    with pytest.raises(BioPackError, match='Source evidence changed'): verify_plan(value, report)


def test_real_content_preflight_and_request_mutation(tmp_path):
    request = request_file(tmp_path)
    receipt = preflight(plan(), [request], tmp_path / 'receipt.json')
    assert receipt['status'] == 'passed' and receipt['scientific_fidelity'] == 'not_run'
    verify_preflight(receipt)
    value = read_json(request); value['parameters']['min_counts'] += 1; write_json(request, value)
    with pytest.raises(BioPackError, match='Request changed'): verify_preflight(receipt)


def test_wrong_h5ad_layer_or_scale_fails_before_generation(tmp_path):
    request = request_file(tmp_path); value = read_json(request)
    value['inputs']['matrix']['scale'] = 'log1p'; write_json(request, value)
    receipt = preflight(plan(), [request], tmp_path / 'receipt.json')
    assert receipt['status'] == 'failed' and receipt['requests'][0]['error']['code'] == 'E_SCHEMA'
    with pytest.raises(BioPackError, match='no model repair'): verify_preflight(receipt)
    value['inputs']['matrix']['scale'] = 'raw_counts'; value['inputs']['matrix']['layer'] = 'missing'; write_json(request, value)
    receipt = preflight(plan(), [request], tmp_path / 'layer.json')
    assert receipt['requests'][0]['error']['code'] == 'E_LAYER'


def test_version_filter_never_falls_back_to_latest(tmp_path):
    report = source_report(); second = copy.deepcopy(report['sources'][0]); second.update(source_id='new', commit='b' * 40, requested_revision='2.0'); report['sources'].append(second)
    build_index(report, tmp_path)
    one = query_index(tmp_path, 'counts', revision='1.0')
    assert one['hits'] and {h['source_id'] for h in one['hits']} == {'method'}
    assert not query_index(tmp_path, 'counts', revision='9.0')['hits']
    assert not query_index(tmp_path, 'counts', source_id='new', revision='1.0')['hits']
    snapshot = capture(report); hit = search_snapshot(snapshot, 'counts')[0]
    document = next(s for s in report['sources'] if s['source_id'] == hit['source_id'])['evidence'][0]['text']
    assert hit['text'] == ''.join(document.splitlines(keepends=True)[hit['line_start']-1:hit['line_end']])


def test_index_corruption_is_detected(tmp_path):
    build_index(source_report(), tmp_path)
    with sqlite3.connect(tmp_path / 'evidence.sqlite3') as db:
        db.execute("UPDATE nodes SET body='{}' WHERE kind='source'")
    with pytest.raises((BioPackError, KeyError)): query_index(tmp_path, 'counts')


def test_retrieval_context_is_bounded_and_preserves_source_identity():
    from biopack.packaging.evidence import source_context
    report=source_report();report['sources'][0]['evidence'][0]['text'] *= 200
    other=copy.deepcopy(report['sources'][0]);other.update(source_id='new',commit='b'*40);report['sources'].append(other)
    views=source_context(report,'counts',source_ids=['method'],max_chars=700)
    assert len(views)==1 and views[0]['commit']=='a'*40
    assert sum(len(e['text']) for e in views[0]['evidence'])<=700
    assert all(e['revision']=='a'*40 for e in views[0]['evidence'])


def test_controller_rejects_bad_input_before_model_generation_or_runtime(tmp_path,monkeypatch):
    from biopack.packaging import controller,environments
    manifest=tmp_path/'sources.yaml';manifest.write_text('sources: []')
    request=request_file(tmp_path);req=read_json(request);req['inputs']['matrix']['layer']='absent';write_json(request,req)
    cap=capability();cap['environment']={'python':'3.11','pip':[]};cap['preprocessing']=[]
    classification=attach_plans({'capabilities':[cap]},source_report())
    class Model:
        def __init__(self,*a):self.usage={'calls':[]}
    monkeypatch.setattr(controller,'Model',Model)
    monkeypatch.setattr(controller,'resolve_sources',lambda *a:(source_report(),{}))
    monkeypatch.setattr(controller,'select_evidence',lambda m,s,g:s)
    monkeypatch.setattr(controller,'discover',lambda *a:classification)
    monkeypatch.setattr(controller,'test_requests',lambda *a:[request])
    monkeypatch.setattr(controller,'generate',lambda *a:pytest.fail('Generation must not run for invalid user data'))
    monkeypatch.setattr(environments,'reuse_capability',lambda *a:pytest.fail('Invalid user data must not reach image reuse'))
    result=controller.package(manifest,tmp_path/'job')
    assert result['capabilities']['qc']['error']['code']=='E_INPUT_PREFLIGHT'
    assert result['capabilities']['qc']['input_preflight']['status']=='failed'


def test_pdf_evidence_keeps_page_identity_even_with_repeated_text():
    report=source_report();report['sources'][0]['kind']='pdf'
    report['sources'][0]['evidence']=[{'file':'paper.pdf','page':i,'text':'RNA counts'} for i in (2,5)]
    chunks=capture(report)['chunks']
    assert {c['page'] for c in chunks}=={2,5}
    assert len({c['evidence_id'] for c in chunks})==2


def test_cli_plan_check_restores_frozen_interface_configuration(tmp_path,capsys):
    from biopack.cli import main
    request=request_file(tmp_path);_,plan=assess_mapping(capability(),source_report())
    write_json(tmp_path/'plan.json',plan)
    write_json(tmp_path/'interfaces.json',{'version':'1.0.0','mode':'defaults','contracts':[],
                                          'preferred_contracts':[plan['contract_id']]})
    assert main(['plan-check','--plan',str(tmp_path/'plan.json'),'--request',str(request),
                 '--interfaces',str(tmp_path/'interfaces.json'),'--output',str(tmp_path/'preflight.json')])==0
    assert read_json(tmp_path/'preflight.json')['status']=='passed'


def test_web_evidence_is_authenticated_scoped_and_read_only(tmp_path):
    from fastapi.testclient import TestClient
    from biopack.web.app import create_app
    from biopack.packaging.controller import record_contract_plans
    app = create_app(tmp_path / 'web', token='local-test-only', start_worker=False)
    job = app.state.store.create({'mode': 'classify', 'goal': 'Fixture'})
    result = attach_plans({'capabilities': [capability()]}, source_report())
    record_contract_plans(app.state.store.root / 'jobs' / job['id'] / 'output', result, source_report())
    with TestClient(app) as client:
        url = '/api/jobs/' + job['id'] + '/evidence'
        assert client.get(url, params={'q': 'counts'}).status_code == 401
        headers = {'Authorization': 'Bearer local-test-only'}
        response = client.get(url, params={'q': 'counts', 'revision': '1.0'}, headers=headers)
        assert response.status_code == 200 and response.json()['hits']
        assert client.get(url, params={'q': 'counts', 'revision': 'other'}, headers=headers).json()['hits'] == []
        detail = client.get('/api/jobs/' + job['id'], headers=headers).json()
        assert detail['contract-plans']['capabilities'][0]['assessment']['scientific_fidelity'] == 'not_run'
        assert detail['evidence-index']['embeddings'] is False
