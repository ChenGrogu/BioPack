"""Frozen before fits: compare native population mappings in canonical identity order."""
from pathlib import Path
import anndata as ad
import numpy as np
import pandas as pd
from biopack.common import read_json, require


def compare(output,reference):
    output=Path(output);reference=Path(reference)
    r=read_json(output/'result.json');a=ad.read_h5ad(output/r['outputs']['core']['path']);b=ad.read_h5ad(reference/'reference.h5ad')
    require('label' in b.obs,'E_REFERENCE','Native population labels missing')
    ix=pd.Index(b.obs.label.astype(str)).get_indexer(a.obs_names);require((ix>=0).all() and len(ix)==b.n_obs,'E_REFERENCE','Different native populations')
    np.testing.assert_array_equal(a.var_names,b.var_names)
    expected=np.asarray(b.X)[ix];actual=np.asarray(a.X)
    np.testing.assert_allclose(actual,expected,rtol=1e-4,atol=1e-5)
    return dict(status='passed',rtol=1e-4,atol=1e-5,max_absolute_error=float(np.max(np.abs(actual-expected))),populations=a.n_obs,locations=a.n_vars,biological_accuracy='not_assessed')
