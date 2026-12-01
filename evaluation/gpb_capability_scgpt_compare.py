"""Frozen cell identity, vocabulary audit and native representation comparison."""
from pathlib import Path
import json
import anndata as ad
import numpy as np


def compare(output,reference,request,assets):
    output=Path(output);reference=Path(reference);request=Path(request);assets=Path(assets)
    q=json.loads(request.read_text());a=ad.read_h5ad(request.parent/q['inputs']['matrix']['path'])
    actual=ad.read_h5ad(output/'embedding.h5ad');expected=np.load(reference/'embedding.npy',allow_pickle=False)
    assert list(actual.obs_names)==json.loads((reference/'ids.json').read_text())==list(a.obs_names)
    x=np.asarray(actual.X);assert x.shape==expected.shape==(a.n_obs,512)
    assert np.isfinite(x).all() and np.allclose(x,expected,rtol=1e-4,atol=1e-5)
    vocab=json.loads((assets/'scgpt/vocab.json').read_text());audit=actual.uns['input_feature_used']
    used=np.array([g in vocab for g in a.var_names]);assert np.array_equal(audit.used.to_numpy(),used)
    assert list(audit.loc[used,'mapped_id'].astype(str))==list(a.var_names[used])
    native=json.loads((reference/'receipt.json').read_text());hashes=actual.uns['biopack']['asset_sha256']
    for key,name in [('checkpoint','best_model.pt'),('vocabulary','vocab.json'),('configuration','args.json')]:
        assert hashes[key]==native['weights'][name]
    return dict(status='passed',cells=a.n_obs,dimensions=512,max_absolute_error=float(np.max(np.abs(x-expected))),rtol=1e-4,atol=1e-5,used_genes=int(used.sum()),omitted_genes=int((~used).sum()),biological_accuracy='not_assessed')
