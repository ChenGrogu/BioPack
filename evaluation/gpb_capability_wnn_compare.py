"""Frozen same-version comparison of full WNN graph, coordinates and native outputs."""
from pathlib import Path
import anndata as ad
import pandas as pd
import numpy as np
from scipy.io import mmread

def compare(output,reference,request=None):
    output=Path(output);reference=Path(reference)
    result=ad.read_h5ad(output/'joint_graph.h5ad');cells=pd.read_csv(reference/'native_cells.tsv',sep='\t',dtype={'cell_id':str,'cluster':str})
    assert list(result.obs_names)==list(cells.cell_id), 'Changed cell identity/order'
    native=mmread(reference/'native_graph.mtx').tocsr();graph=result.X.tocsr();assert graph.shape==native.shape
    diff=graph-native;maximum=float(np.max(np.abs(diff.data))) if diff.nnz else 0.
    assert maximum<=1e-6, 'WNN graph differs'
    umap=pd.read_csv(reference/'native_umap.tsv',sep='\t',header=None,index_col=0)
    assert list(umap.index)==list(result.obs_names)
    np.testing.assert_allclose(result.obsm['joint_umap'],umap.values,rtol=1e-5,atol=1e-6)
    # Compare cluster co-membership independently of arbitrary cluster names.
    joined=pd.DataFrame({'a':result.obs.cluster.astype(str).to_numpy(),'b':cells.cluster})
    assert joined.groupby('a').b.nunique().max()==joined.groupby('b').a.nunique().max()==1
    assert 'rna_weight' in result.obs
    np.testing.assert_allclose(result.obs.rna_weight.to_numpy(),cells.rna_weight,rtol=1e-5,atol=1e-6)
    for name in ('pca','lsi'):
        native_values=pd.read_csv(reference/f'native_{name}.tsv',sep='\t',header=None,index_col=0)
        assert list(native_values.index)==list(result.obs_names)
        np.testing.assert_allclose(result.obsm[name],native_values.values,rtol=1e-5,atol=1e-6)
    for modality in ('rna','atac'):
        assert (output/f'selected_{modality}_features.txt').read_text().splitlines()==(reference/f'native_{modality}_features.txt').read_text().splitlines()
    return dict(status='passed',cells=result.n_obs,graph_nnz=graph.nnz,max_graph_absolute_difference=maximum,
        rtol=1e-5,atol=1e-6,compared=['cell IDs','complete graph','UMAP','cluster co-membership','RNA weights','PCA','LSI','selected features'])
