"""Fixed same-native-method checks, not an across-method accuracy metric."""
import json
from pathlib import Path
import anndata as ad
import numpy as np
import pandas as pd


def compare(actual,reference):
    actual=Path(actual);result=json.loads((actual/'result.json').read_text())
    a=ad.read_h5ad(actual/result['outputs']['core']['path'])
    b=pd.read_csv(Path(reference)/'reference.tsv',sep='\t',index_col=0)
    np.testing.assert_array_equal(a.obs_names,b.index)
    x=np.asarray(a.X);np.testing.assert_allclose(x,b.to_numpy(),rtol=1e-6,atol=1e-8)
    np.testing.assert_allclose(x.sum(axis=1),1,rtol=1e-6,atol=1e-8)
    return dict(status='passed',rtol=1e-6,atol=1e-8,ordered_ids='exact',native_cell_topic_probabilities=True)
