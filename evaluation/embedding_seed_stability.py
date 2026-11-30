"""Rotation/scale-invariant descriptive seed sensitivity, not biological truth."""
from itertools import combinations
from pathlib import Path
import anndata as ad
import numpy as np
from biopack.common import read_json,require


def normalized_gram_distance(x,y):
    x=np.asarray(x,dtype=np.float64);y=np.asarray(y,dtype=np.float64)
    require(x.ndim==y.ndim==2 and x.shape[0]==y.shape[0],'E_IDENTITY','Embedding object axes differ')
    require(np.isfinite(x).all() and np.isfinite(y).all(),'E_OUTPUT','Nonfinite embedding')
    # ||XX^T||_F = ||X^TX||_F and <XX^T,YY^T> = ||X^TY||_F^2.
    # This avoids allocating an n_cells squared matrix on full captures.
    nx=np.linalg.norm(x.T@x,'fro');ny=np.linalg.norm(y.T@y,'fro')
    require(nx>0 and ny>0,'E_OUTPUT','Zero embedding has no normalized Gram matrix')
    squared=2-2*np.square(x.T@y).sum()/(nx*ny)
    require(squared>=-1e-10,'E_NUMERIC','Unexpected numerical Gram error')
    return float(np.sqrt(max(0.,squared)))


def compare(outputs):
    rows=[]
    for left,right in combinations(outputs,2):
        matrices=[];ids=[]
        for item in (left,right):
            out=Path(item['output']);r=read_json(out/'result.json')
            require(r['status']=='passed','E_EXECUTION','Only actual successful analyses can be compared')
            a=ad.read_h5ad(out/r['outputs']['core']['path']);ids.append(a.obs_names.to_numpy());matrices.append(np.asarray(a.X))
        np.testing.assert_array_equal(ids[0],ids[1])
        rows.append(dict(seed_a=left['seed'],seed_b=right['seed'],cells=len(ids[0]),
                         normalized_gram_distance=normalized_gram_distance(*matrices),
                         interpretation='Within-method stochastic sensitivity only; no accuracy or biological-truth claim'))
    return rows
