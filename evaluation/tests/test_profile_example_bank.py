import pytest
from biopack.common import write_json,sha256
from evaluation.verify_profile_example_bank import contained,validate_case
from evaluation.build_profile_example_bank import relocate_request,common_output_rows


def test_relocation_changes_paths_only_and_preserves_full_bytes(tmp_path):
    src=tmp_path/'source';src.mkdir();f=src/'matrix.h5ad';f.write_bytes(b'fixture bytes, not a biological analysis')
    request=dict(contract_id='fixture/task@1',inputs={'matrix':dict(path='matrix.h5ad',sha256=sha256(f),scale='raw_counts')},parameters={'keep':'same'},execution={'seed':17})
    p=src/'request.json';write_json(p,request);root=tmp_path/'bank';root.mkdir()
    receipt=relocate_request(p,root/'cases/positive.json',root,{})
    assert receipt['source_sha256']==sha256(p)
    assert (root/'assets'/(sha256(f)+'.h5ad')).read_bytes()==f.read_bytes()


def test_relocation_rejects_changed_source(tmp_path):
    f=tmp_path/'matrix.h5ad';f.write_bytes(b'changed')
    p=tmp_path/'request.json';write_json(p,dict(inputs={'matrix':dict(path=f.name,sha256='0'*64)}))
    with pytest.raises(Exception,match='Original example input changed'):relocate_request(p,tmp_path/'bank/request.json',tmp_path/'bank',{})


def test_identical_bytes_with_different_suffixes_share_one_asset(tmp_path):
    a=tmp_path/'a.h5ad';b=tmp_path/'b.other';a.write_bytes(b'fixture');b.write_bytes(a.read_bytes())
    p=tmp_path/'request.json';write_json(p,dict(contract_id='fixture/task@1',inputs={
        'a':dict(path=a.name,sha256=sha256(a)),'b':dict(path=b.name,sha256=sha256(b))}))
    root=tmp_path/'bank';root.mkdir();assets={}
    relocate_request(p,root/'cases/request.json',root,assets)
    assert len(assets)==1


@pytest.mark.parametrize('path',['../outside.json','C:/private/state.json'])
def test_verifier_rejects_escaping_paths(tmp_path,path):
    with pytest.raises(Exception,match='path'):contained(tmp_path,path)


def test_case_cannot_silently_switch_interface(tmp_path):
    p=tmp_path/'request.json';write_json(p,dict(contract_id='different/task@1'))
    case=dict(request=p.name,request_sha256=sha256(p),contract_id='expected/task@1')
    with pytest.raises(Exception,match='interface changed'):validate_case(tmp_path,case)


def test_output_selection_uses_common_requests_not_first_method_rows():
    cid='cell_annotation/reference_transfer@2.0.0'
    def row(method,request):return dict(contract_id=cid,runtime='docker',status='passed',independent_fidelity='passed',method=method,request_sha256=request)
    selected=common_output_rows([row('a','data1'),row('b','data2'),row('a','data2')])
    assert {r['method'] for r in selected}=={'a','b'}
    assert {r['request_sha256'] for r in selected}=={'data2'}


def test_output_selection_rejects_no_common_request():
    rows=[dict(contract_id='cell_annotation/reference_transfer@2.0.0',runtime='docker',status='passed',independent_fidelity='passed',
        method=method,request_sha256=method) for method in ('a','b')]
    with pytest.raises(Exception,match='No byte-identical'):common_output_rows(rows)


@pytest.mark.parametrize('failure_phase',['input','output'])
def test_output_negative_requires_reaching_output_checks(tmp_path,monkeypatch,failure_phase):
    from biopack.common import BioPackError
    from evaluation import verify_profile_example_bank as verifier
    request=tmp_path/'request.json';write_json(request,dict(contract_id='fixture/task@1',inputs={}))
    fixture=tmp_path/'fixture.json';write_json(fixture,dict(status='expected_invalid_fixture',contract_id='fixture/task@1',outputs={'core':{}}))
    def reject(*args):raise BioPackError('E_OUTPUT','Diagnostic rejection')
    monkeypatch.setattr(verifier,'validate_inputs',reject if failure_phase=='input' else lambda *args:({},{}))
    monkeypatch.setattr(verifier,'validate_output',reject)
    case=dict(id='fixture',kind='output_negative',contract_id='fixture/task@1',request=request.name,
        request_sha256=sha256(request),result=fixture.name,result_sha256=sha256(fixture),expected='rejected',expected_error_code='E_OUTPUT')
    result=validate_case(tmp_path,case)
    assert result['correct']==(failure_phase=='output')
