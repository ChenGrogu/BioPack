"""Scoped configuration checks, not model or biological execution evidence."""
import copy

import pytest

from biopack.common import BioPackError
from evaluation.experiment_onboarding_recovery import case_settings

CID='dimensionality_reduction/atac_binary_embedding@1.0.0'


def test_historical_case_keeps_full_catalogue_and_attempt_local_jobs(tmp_path):
    case={'contract_id':CID}
    config,root=case_settings(case,tmp_path)
    assert config=={'version':'1.0.0','mode':'defaults','contracts':[]}
    assert root==tmp_path/'runtime-jobs'
    assert case=={'contract_id':CID}


@pytest.mark.parametrize('cid',[CID,'cell_annotation/reference_transfer@2.0.0'])
def test_explicit_scope_and_job_root_do_not_mutate_case_or_operator(tmp_path,monkeypatch,cid):
    import os
    monkeypatch.setenv('BIOPACK_JOB_ROOT','operator-root')
    case={'contract_id':cid,'interface_config':{'version':'1.0.0','mode':'defaults','contracts':[],
        'preferred_contracts':[cid]},'runtime_job_root':str(tmp_path/'selected-jobs')}
    original=copy.deepcopy(case)
    config,root=case_settings(case,tmp_path/'output')
    assert config['preferred_contracts']==[cid] and root==tmp_path/'selected-jobs'
    assert case==original and os.environ['BIOPACK_JOB_ROOT']=='operator-root'


def test_unknown_preferred_interface_is_rejected(tmp_path):
    case={'contract_id':CID,'interface_config':{'version':'1.0.0','mode':'defaults','contracts':[],
        'preferred_contracts':['invented/interface@1.0.0']}}
    with pytest.raises(BioPackError,match='Unknown preferred'):case_settings(case,tmp_path)


def test_scope_cannot_exclude_requested_interface(tmp_path):
    case={'contract_id':CID,'interface_config':{'version':'1.0.0','mode':'defaults','contracts':[],
        'preferred_contracts':['cell_qc/rna_counts@1.0.0']}}
    with pytest.raises(BioPackError,match='missing from the candidate scope'):case_settings(case,tmp_path)


def test_relative_job_root_is_rejected_before_worker(tmp_path):
    with pytest.raises(BioPackError,match='absolute path'):
        case_settings({'contract_id':CID,'runtime_job_root':'operator-relative'},tmp_path)
