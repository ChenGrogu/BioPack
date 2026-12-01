"""Frozen scientific checks shared by Docker and native SIF results."""
from pathlib import Path
import json
import anndata as ad
import pandas as pd
import numpy as np
from scipy import sparse


def compare(output, reference, request):
    o=Path(output);r=Path(reference);req=json.loads(Path(request).read_text())
    source=ad.read_h5ad(Path(request).parent/req['inputs']['locations']['path'])
    a=ad.read_h5ad(o/'graph.h5ad');b=ad.read_h5ad(r/'graph.h5ad')
    assert list(a.obs_names)==list(b.obs_names)==list(source.obs_names),'Location identity/order'
    assert list(a.var_names)==list(source.obs_names),'Graph column identity/order'
    x=sparse.csr_matrix(a.X);y=sparse.csr_matrix(b.X)
    assert x.shape==(source.n_obs,source.n_obs) and (x!=y).nnz==0,'Original spatial graph differs'
    assert (x!=x.T).nnz==0 and not x.diagonal().any() and (x.data==1).all(),'Invalid grid adjacency'
    assert np.array_equal(a.obsm['spatial'],source.X),'Measured coordinates changed'
    x=pd.read_csv(o/'enrichment.tsv',sep='\t',keep_default_na=False)
    y=pd.read_csv(r/'enrichment.tsv',sep='\t',keep_default_na=False)
    for col in ['source_label','target_label','count','test_status']:
        assert x[col].tolist()==y[col].tolist(),f'Native {col} differs'
    present=x.test_status.eq('tested')
    assert (x.loc[~present,'zscore']=='').all(),'Undefined native scores must be null'
    assert np.allclose(x.loc[present,'zscore'].astype(float),y.loc[present,'zscore'].astype(float),rtol=1e-7,atol=1e-8),'Native permutation score differs'
    return dict(status='passed',locations=source.n_obs,labels=int(source.obs[req['parameters']['cluster_key']].nunique()),pairs=len(x),undefined_scores=int((~present).sum()),reference=str(r),tolerance=dict(rtol=1e-7,atol=1e-8),graph='exact')
