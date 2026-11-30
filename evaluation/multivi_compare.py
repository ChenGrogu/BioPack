"""Pre-fit numerical/feature/identity rules, not biological benchmark accuracy."""
from pathlib import Path
import anndata as ad
import numpy as np
import pandas as pd
from biopack.common import read_json


def compare(output,reference):
    output=Path(output);reference=Path(reference);result=read_json(output/'result.json')
    a=ad.read_h5ad(output/result['outputs']['core']['path']);b=pd.read_csv(reference/'reference.tsv',sep='\t',index_col=0)
    np.testing.assert_array_equal(a.obs_names,b.index)
    np.testing.assert_allclose(a.X,b.to_numpy(),rtol=1e-4,atol=1e-5)
    for role in ('rna','atac'):
        actual=pd.read_csv(output/(role+'_features.tsv'),sep='\t',dtype=str).feature_id
        expected=pd.read_csv(reference/(role+'_features.txt'),header=None,dtype=str)[0]
        np.testing.assert_array_equal(actual,expected)
    return dict(status='passed',rtol=1e-4,atol=1e-5,all_ids_and_selected_features='exact',max_absolute_error=float(np.max(np.abs(a.X-b.to_numpy()))),biological_accuracy='not_assessed')
