"""Frozen comparison of identities, integer counts and unassigned reasons."""
from pathlib import Path
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse
from biopack.common import read_json,sha256,require


def compare(adapter_output,reference_output):
    actual,reference=Path(adapter_output),Path(reference_output)
    result=read_json(actual/'result.json');receipt=read_json(reference/'receipt.json')
    desc=result['outputs']['core'];require(sha256(actual/desc['path'])==desc['sha256'],'E_CHECKSUM','Adapter output changed')
    require(sha256(reference/'reference.tsv')==receipt['counts_sha256'] and sha256(reference/'reference.tsv.summary')==receipt['summary_sha256'],
            'E_CHECKSUM','Native reference changed')
    obj=ad.read_h5ad(actual/desc['path']);tab=pd.read_csv(reference/'reference.tsv',sep='\t',comment='#',dtype={'Geneid':str})
    np.testing.assert_array_equal(obj.var_names,tab.Geneid)
    counts=obj.layers['counts'];values=counts.toarray() if sparse.issparse(counts) else np.asarray(counts)
    np.testing.assert_array_equal(values,tab.iloc[:,-1].to_numpy().reshape(1,-1))
    summary=pd.read_csv(reference/'reference.tsv.summary',sep='\t')
    expected={str(r.iloc[0]):int(r.iloc[1]) for _,r in summary.iterrows()}
    require(obj.uns['assignment_summary']==expected,'E_FIDELITY','Native assignment reasons differ')
    return dict(status='passed',comparison='exact_integer_counts_and_native_assignment_summary',regions=obj.n_vars,
                reference_counts_sha256=receipt['counts_sha256'],independent_fit_count_increment=0)
