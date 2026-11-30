import numpy as np
import pytest
from biopack.common import BioPackError
from evaluation.embedding_seed_stability import normalized_gram_distance


def test_algebra_matches_explicit_full_gram_and_is_rotation_invariant():
    rng=np.random.default_rng(19);x=rng.normal(size=(31,4));y=rng.normal(size=(31,3))
    a=x@x.T;b=y@y.T
    expected=np.linalg.norm(a/np.linalg.norm(a)-b/np.linalg.norm(b))
    assert normalized_gram_distance(x,y)==pytest.approx(expected,rel=1e-12,abs=1e-12)
    q,_=np.linalg.qr(rng.normal(size=(4,4)))
    assert normalized_gram_distance(x,7*x@q)<5e-8


def test_invalid_embeddings_not_reported_as_stable():
    with pytest.raises(BioPackError):normalized_gram_distance(np.zeros((3,2)),np.ones((3,2)))
    with pytest.raises(BioPackError):normalized_gram_distance(np.ones((3,2)),np.ones((4,2)))
    with pytest.raises(BioPackError):normalized_gram_distance(np.full((3,2),np.nan),np.ones((3,2)))
