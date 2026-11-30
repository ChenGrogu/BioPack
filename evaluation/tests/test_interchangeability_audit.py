import copy
import pytest
from evaluation.formal_interchangeability_audit import core_path, group_rows, verify


def test_output_traversal_is_rejected(tmp_path):
    with pytest.raises(Exception,match='escapes'):
        core_path(tmp_path,dict(path='../hidden.tsv'))


def test_changed_file_is_not_silently_accepted(tmp_path):
    f=tmp_path/'result.tsv';f.write_text('actual')
    with pytest.raises(Exception,match='changed'):
        verify(f,'0'*64,{})


def row(family,request='a'):
    return dict(status='passed_byte_integrity',contract_id='example/a@1.0.0',dataset='d',runtime='docker',
        request=dict(sha256=request),inputs=dict(x=dict(sha256='same')),core_semantic_type='embedding',core_format='h5ad',
        family=family,method=family,image_id='shared')


def test_same_algorithm_twice_and_path_changed_requests_do_not_count():
    assert group_rows([row('same'),row('same')])[0]['status']=='failed_interchangeability'
    assert group_rows([row('a'),row('b','path_changed')])[0]['status']=='failed_interchangeability'
    assert group_rows([row('a'),row('b')])[0]['status']=='passed_byte_identity'


def test_input_hash_and_output_semantics_must_match():
    a,b=row('a'),row('b');b['inputs']['x']['sha256']='changed'
    assert group_rows([a,b])[0]['status']=='failed_interchangeability'
    b=row('b');b['core_semantic_type']='corrected_matrix'
    assert group_rows([a,b])[0]['status']=='failed_interchangeability'
