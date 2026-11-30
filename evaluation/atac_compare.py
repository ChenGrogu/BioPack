"""Predeclared geometry comparison. Does not compare different algorithms."""
from pathlib import Path
import anndata as ad
import numpy as np
import pandas as pd
from biopack.common import require

TOLERANCE=1e-5

def geometry_error(x,y):
    require(x.shape==y.shape and np.isfinite(x).all() and np.isfinite(y).all(), 'E_FIDELITY','Shape/finite-value mismatch')
    a=x@x.T;b=y@y.T
    na=np.linalg.norm(a);nb=np.linalg.norm(b)
    require(na>0 and nb>0,'E_FIDELITY','Zero embedding cannot be compared')
    return float(np.linalg.norm(a/na-b/nb))

def compare(output,reference):
    actual=ad.read_h5ad(Path(output)/'embedding.h5ad')
    expected=pd.read_csv(Path(reference)/'reference.tsv',sep='\t',index_col=0)
    require(list(actual.obs_names)==list(expected.index),'E_FIDELITY','Reference cell order differs')
    error=geometry_error(np.asarray(actual.X),expected.to_numpy())
    require(error<=TOLERANCE,'E_FIDELITY',f'Normalized Gram error {error} exceeds {TOLERANCE}')
    return {'status':'passed','normalized_gram_error':error,'tolerance':TOLERANCE,'ordered_ids':'exact',
            'interpretation':'same method, invariant to orthogonal coordinates and overall scale; not cross-method agreement'}
