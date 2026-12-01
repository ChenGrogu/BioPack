import numpy as np
import pytest
from scipy import sparse
from biopack.common import BioPackError
from evaluation.gpb_capability_scanpy_compare_v2 import close


@pytest.mark.parametrize('factory',[sparse.csr_matrix,sparse.csr_array])
def test_identical_sparse_and_all_zero_matrices(factory):
    a=factory([[0.,1.],[2.,0.]])
    close(a,a.copy());close(factory((3,4)),factory((3,4)))
    close(a,a.copy(),exact=True)


@pytest.mark.parametrize('factory',[sparse.csr_matrix,sparse.csr_array])
@pytest.mark.parametrize('actual,reference',[(1.,1.000005),(0.,0.0000005),(100.,100.0005)])
def test_original_asymmetric_allclose_threshold_is_preserved(factory,actual,reference):
    a=factory([[actual,0.],[0.,0.]]);b=factory([[reference,0.],[0.,0.]])
    assert np.allclose(a.toarray(),b.toarray(),rtol=1e-5,atol=1e-6)
    close(a,b)
    with pytest.raises(BioPackError):close(a,b,exact=True)


@pytest.mark.parametrize('actual,reference',[(1.,1.01),(0.,0.00001),(100.,100.01)])
def test_changed_values_are_rejected_at_old_tolerance(actual,reference):
    a=sparse.csr_matrix([[actual,0.]]);b=sparse.csr_matrix([[reference,0.]])
    with pytest.raises(BioPackError):close(a,b)


def test_nonfinite_and_shape_mismatch_rejected():
    with pytest.raises(BioPackError):close(sparse.csr_matrix([[np.nan]]),sparse.csr_matrix([[0.]]))
    with pytest.raises(BioPackError):close(sparse.csr_matrix((2,3)),sparse.csr_matrix((3,2)))
