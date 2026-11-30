import copy
import pytest
from biopack.common import BioPackError
from evaluation.recovered_arena_baseline_fidelity import path_independent_request


def request():
    return dict(contract_id='task/profile@1.0.0', inputs={'matrix':dict(path='old/file.h5ad',sha256='a'*64,scale='raw_counts',layer='counts')},
                parameters={'contrast':{'numerator':'A','denominator':'B'}}, execution={'seed':17})


def test_only_transport_paths_may_differ():
    old=request(); new=copy.deepcopy(old);new['inputs']['matrix']['path']='different/input.h5ad'
    assert path_independent_request(old)==path_independent_request(new)
    assert old['inputs']['matrix']['path']=='old/file.h5ad'


@pytest.mark.parametrize('field,value',[('scale','log_normalized'),('layer','X'),('sha256','b'*64)])
def test_scientific_or_content_change_cannot_bind_to_same_reference(field,value):
    old=request();new=copy.deepcopy(old);new['inputs']['matrix'][field]=value
    assert path_independent_request(old)!=path_independent_request(new)


def test_seed_and_contrast_are_not_removed():
    old=request();new=copy.deepcopy(old);new['execution']['seed']=29
    assert path_independent_request(old)!=path_independent_request(new)
    new=copy.deepcopy(old);new['parameters']['contrast']={'numerator':'B','denominator':'A'}
    assert path_independent_request(old)!=path_independent_request(new)


def test_missing_content_receipt_is_rejected():
    old=request();old['inputs']['matrix'].pop('sha256')
    with pytest.raises(BioPackError):path_independent_request(old)
