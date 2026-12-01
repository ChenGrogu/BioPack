"""Development correction for empty sparse differences; original tolerances unchanged."""
from pathlib import Path
import numpy as np
from scipy import sparse
from biopack.common import read_json,sha256,require

def close(x,y,exact=False):
    require(x.shape==y.shape,'E_FIDELITY','Matrix shape differs')
    if sparse.issparse(x) or sparse.issparse(y):
        x=sparse.csr_matrix(x);y=sparse.csr_matrix(y)
        require(np.isfinite(x.data).all() and np.isfinite(y.data).all(),'E_FIDELITY','Nonfinite sparse values')
        d=(x-y).tocoo()
        if d.nnz == 0:
            return
        selected = y[d.row,d.col]
        selected = selected.toarray() if sparse.issparse(selected) else np.asarray(selected)
        tolerance=0 if exact else 1e-6+1e-5*np.abs(selected.ravel())
        require(not d.nnz or np.all(np.abs(d.data)<=tolerance),'E_FIDELITY','Sparse numeric difference')
    else:
        require(np.array_equal(x,y) if exact else np.allclose(x,y,rtol=1e-5,atol=1e-6,equal_nan=False),'E_FIDELITY','Numeric difference')

def compare(output,reference,request):
    import anndata as ad
    import numpy as np
    import pandas as pd
    from scipy import sparse
    from sklearn.metrics import adjusted_rand_score
    o=Path(output);r=Path(reference);req=read_json(request);p=req['parameters']
    a=ad.read_h5ad(o/'analysis.h5ad');b=ad.read_h5ad(r/'analysis.h5ad')
    source=ad.read_h5ad(Path(request).parent/req['inputs']['matrix']['path'])
    require(list(a.obs_names)==list(b.obs_names)==list(source.obs_names),'E_FIDELITY','Cell identity/order differs')
    require(list(a.var_names)==list(b.var_names)==list(source.var_names),'E_FIDELITY','Feature identity/order differs')
    close(a.layers['counts'],source.layers[req['inputs']['matrix']['layer']],True)
    close(a.X,b.X);close(a.var['highly_variable'].to_numpy(),b.var['highly_variable'].to_numpy(),True)
    require(a.obsm['X_pca'].shape==(a.n_obs,p['n_pcs']) and a.obsm['X_umap'].shape==(a.n_obs,2),'E_OUTPUT','Embedding dimensions differ')
    for key in ('X_pca','X_umap'):close(a.obsm[key],b.obsm[key])
    for key in ('connectivities','distances'):close(a.obsp[key],b.obsp[key])
    x=pd.read_csv(o/'clusters.tsv',sep='\t',dtype={'object_id':str,'cluster':str})
    y=pd.read_csv(r/'clusters.tsv',sep='\t',dtype={'object_id':str,'cluster':str})
    require(x.object_id.tolist()==y.object_id.tolist(),'E_OUTPUT','Core cell order differs')
    ari=adjusted_rand_score(x.cluster,y.cluster);require(ari==1.0,'E_FIDELITY','Native cell partition differs')
    require(x.cluster.tolist()==a.obs.leiden.astype(str).tolist(),'E_OUTPUT','Core and object clusters differ')
    for key in ('total_counts','n_genes_by_counts'):close(x[key].to_numpy(),y[key].to_numpy(),True)
    x=pd.read_csv(o/'markers.tsv',sep='\t',dtype={'cluster':str,'gene':str})
    y=pd.read_csv(r/'markers.tsv',sep='\t',dtype={'cluster':str,'gene':str})
    require(list(x.columns)==list(y.columns),'E_OUTPUT','Marker schema differs')
    # Compare each native cluster's top markers; no post-outcome rank tolerance.
    for name in ('cluster','rank','gene'):require(x[name].tolist()==y[name].tolist(),'E_FIDELITY','Marker identity/ranking differs')
    for name in ('score','logfoldchanges','pvals','pvals_adj'):close(x[name].to_numpy(),y[name].to_numpy())
    return dict(status='passed',cells=a.n_obs,genes=a.n_vars,clusters=int(a.obs.leiden.nunique()),cluster_ari=ari,
        output_files={name:sha256(o/name) for name in ('clusters.tsv','analysis.h5ad','markers.tsv')},reference=str(r),tolerances=dict(rtol=1e-5,atol=1e-6))

