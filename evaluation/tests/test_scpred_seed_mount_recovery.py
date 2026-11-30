import copy
import pytest
from biopack.common import sha256
from evaluation.recover_scpred_seed_mount import recovery_plan, verified_stage


def fixture():
    rows=[dict(dataset=str(i//2),seed=(29,43)[i%2],request_sha256=str(i),status='not_run') for i in range(6)]
    for row in rows[:3]:
        row.update(status='passed',adapter_analysis_status='passed',native={'status':'passed'},comparison={'status':'passed'})
    rows[3].update(status='failed',adapter_analysis_status='passed',native={'status':'failed'})
    return dict(status='blocked_remaining_not_run',runs=rows),dict(requests=copy.deepcopy(rows))


def test_only_missing_work_is_selected():
    plan=recovery_plan(*fixture())
    assert sum(r['adapter_action']=='execute' for r in plan)==2
    assert sum(r['native_action']=='execute' for r in plan)==3


def test_recovery_rejects_changed_seed():
    prior,lock=fixture();prior['runs'][4]['seed']=999
    with pytest.raises(Exception,match='change seed selection'):recovery_plan(prior,lock)


def test_recovery_cannot_replace_failed_scientific_comparison():
    prior,lock=fixture();prior['runs'][3]['native']['status']='passed'
    with pytest.raises(Exception,match='replace completed'):recovery_plan(prior,lock)


def test_incomplete_success_is_rejected():
    prior,lock=fixture();prior['runs'][0]['native']['status']='failed'
    with pytest.raises(Exception,match='lacks complete'):recovery_plan(prior,lock)


def test_staging_checks_content_and_never_overwrites(tmp_path):
    source=tmp_path/'source';source.write_bytes(b'actual fixture input');target=tmp_path/'stage'/'input'
    row=verified_stage(source,target,sha256(source));assert sha256(target)==row['sha256']
    with pytest.raises(Exception,match='replace an existing'):verified_stage(source,target,sha256(source))


def test_staging_rejects_changed_input_before_copy(tmp_path):
    source=tmp_path/'source';source.write_bytes(b'changed');target=tmp_path/'stage'
    with pytest.raises(Exception,match='differs from frozen'):verified_stage(source,target,'0'*64)
    assert not target.exists()
