"""Prepare distinct valid inputs before generation, with fixed reference hash."""
import anndata as ad
import numpy as np
from scipy import sparse
from biopack.common import ROOT,read_json,write_json,sha256

def main():
    fixture=ROOT/'examples/fixtures'
    for name in ('cluster','embedding'):
        req=read_json(fixture/f'{name}.json'); d=req['inputs']['matrix']; a=ad.read_h5ad(fixture/d['path'])
        a=a[::2].copy(); a.obs_names=['second_'+x for x in a.obs_names]
        path=fixture/f'{name}-second.h5ad'; a.write_h5ad(path)
        d.update(path=path.name,sha256=sha256(path)); write_json(fixture/f'{name}-second.json',req)
    from sklearn.decomposition import PCA
    a=ad.read_h5ad(ROOT/'examples/data/real/pbmc3k-subset.h5ad')
    x=a.layers['counts']; x=x.toarray() if sparse.issparse(x) else x
    y=PCA(n_components=5,random_state=17).fit_transform(np.log1p(x))
    req=read_json(fixture/'cluster.json'); d=req['inputs']['matrix']
    b=ad.AnnData(y,obs=a.obs.copy()); b.uns['biopack']={k:v for k,v in d.items() if k not in ('path','sha256','format','semantic_type','axis','layer')}
    path=ROOT/'examples/data/real/cluster-embedding.h5ad'; b.write_h5ad(path); d.update(path=path.name,sha256=sha256(path))
    write_json(path.parent/'cluster.json',req)
    write_json(ROOT/'evaluation/automatic-freeze.json',{'reference_sha256':sha256(ROOT/'evaluation/automatic_reference.py'),'purpose':'Development evaluation frozen before generated adapters; not independent heldout'})

if __name__=='__main__': main()
