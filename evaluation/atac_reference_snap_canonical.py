"""New reference attempt: explicit CSR ordering then lossless I32 -> F64.

The first frozen script remains unchanged. No adapter imports or altered method.
"""
import importlib.metadata
import json
from pathlib import Path
import sys
import anndata
import numpy as np
import pandas
from scipy import sparse
import snapatac2

assert importlib.metadata.version('snapatac2')=='2.8.0'
request_path=Path(sys.argv[1]);request=json.loads(request_path.read_text());out=Path(sys.argv[2])
d=request['inputs']['matrix'];a=anndata.read_h5ad(request_path.parent/d['path'])
original=a.X if d['layer']=='X' else a.layers[d['layer']]
assert sparse.issparse(original)
original=sparse.csr_matrix(original)
before=original.copy()
original.sort_indices()
assert (original != before).nnz == 0
assert original.has_canonical_format
assert np.isfinite(original.data).all() and (np.abs(original.data)<=2**53).all()
converted=original.astype(np.float64)
assert np.array_equal(converted.indptr,original.indptr) and np.array_equal(converted.indices,original.indices)
assert np.array_equal(converted.data.astype(original.dtype),original.data)
a.X=converted
(out/'input-conversion.json').write_text(json.dumps({'from_dtype':str(original.dtype),'to_dtype':'float64',
    'shape':list(original.shape),'nnz':int(original.nnz),'sparse_indices':'exact','value_roundtrip':'exact',
    'normalization_applied':False,'csr_sort_values_and_coordinates':'exact mathematical equality','reason':'SnapATAC2 native I32 conversion unsupported in first frozen reference'},indent=2))
eigenvalues,embedding=snapatac2.tl.spectral(a,n_comps=request['parameters']['n_components'],
                    features=None,random_state=request['execution']['seed'],distance_metric='cosine',
                    sample_size=None,weighted_by_sd=False,inplace=False)
pandas.DataFrame(embedding,index=a.obs_names).to_csv(out/'reference.tsv',sep='\t',
                                                    index_label='object_id',float_format='%.17g')
print({name:importlib.metadata.version(name) for name in ('snapatac2','numpy','anndata','scipy')})
