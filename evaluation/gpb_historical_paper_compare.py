"""Original historical workflow comparison; frozen before any fit."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from scipy import sparse


def compare(output, reference, request=None):
    output,reference=Path(output),Path(reference)
    original=pd.read_csv(reference/'native_input_qc.tsv',sep='\t',index_col=0)
    kept=pd.read_csv(reference/'native_cells.tsv',sep='\t',index_col=0)
    actual=pd.read_csv(output/'clusters.tsv',sep='\t',dtype={'object_id':str,'keep':str,'cluster':str},keep_default_na=False).set_index('object_id')
    assert list(actual.index)==list(original.index), 'Input identity/order lost'
    keep=original.index.isin(kept.index)
    assert set(actual.keep)<= {'true','false'}
    np.testing.assert_array_equal(actual.keep.eq('true').to_numpy(),keep)
    assert actual.loc[~keep,'cluster'].eq('').all(), 'Filtered cells have invented clusters'
    for key in ['n_counts','n_genes','percent_ribo','percent_top50']:
        np.testing.assert_allclose(pd.to_numeric(actual[key]),original[key],rtol=1e-6,atol=1e-6)
    expected_clusters=kept.loc[actual.index[keep],'leiden_hm_r0_5'].astype(str)
    partitions=pd.DataFrame({'a':actual.loc[keep,'cluster'].to_numpy(),'b':expected_clusters.to_numpy()})
    assert partitions.groupby('a').b.nunique().max()==partitions.groupby('b').a.nunique().max()==1
    # Supplementary native products remain together with the complete workflow.
    cells=pd.read_csv(output/'retained_cells.tsv',sep='\t',dtype=str).set_index('object_id')
    assert list(cells.index)==list(kept.index)
    for resolution in ['0_1','0_3','0_5','0_7','0_9']:
        k='leiden_hm_r'+resolution
        pair=pd.DataFrame({'a':cells[k].to_numpy(),'b':kept[k].astype(str).to_numpy()})
        assert pair.groupby('a').b.nunique().max()==pair.groupby('b').a.nunique().max()==1
    features=pd.read_csv(reference/'native_features.tsv',sep='\t',index_col=0)
    assert (output/'retained_features.txt').read_text().splitlines()==list(features.index)
    for key in ['X_pca','X_pca_hm','X_umap_hm']:
        np.testing.assert_allclose(np.load(output/(key+'.npy')),np.load(reference/(key+'.npy')),rtol=1e-5,atol=1e-6)
    for key in ['connectivities','distances']:
        a=sparse.load_npz(output/(key+'.npz')).tocsr();b=sparse.load_npz(reference/(key+'.npz')).tocsr()
        assert a.shape==b.shape
        delta=a-b
        assert (np.abs(delta.data)<=1e-6).all(), key+' differs'
    summary=pd.read_csv(output/'entry_factor_summary.tsv',sep='\t');native=pd.read_csv(reference/'native_entry_factor_summary.tsv',sep='\t')
    for key in ['cell_type','gene','cells','status']:assert list(summary[key])==list(native[key])
    for key in ['mean_log_expression','fraction_expressing']:
        np.testing.assert_allclose(summary[key],native[key],rtol=1e-6,atol=1e-7,equal_nan=True)
    return dict(status='passed',input_cells=len(original),retained_cells=len(kept),retained_genes=len(features),embedding_rtol=1e-5,embedding_atol=1e-6,graph_atol=1e-6,
                scope='Same historical algorithm with declared API conversion repair; no equivalence claim to unavailable author input/output')
