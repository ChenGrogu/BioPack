"""Independent Scanpy calls for the engineering case, executed inside its image.

This does not import a BioPack adapter. Tolerances are fixed before comparison.
Mount request data at /data, accepted output at /accepted, and write /reference.
"""
import argparse
import json
from pathlib import Path
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse
import scanpy as sc

parser=argparse.ArgumentParser()
parser.add_argument('--request',required=True)
args=parser.parse_args()
request_path=Path(args.request);req=json.loads(request_path.read_text())
desc=req['inputs']['matrix'];adata=ad.read_h5ad(request_path.parent/desc['path'])
adata.X=(adata.X if desc['layer']=='X' else adata.layers[desc['layer']]).copy()
result=json.loads(Path('/accepted/result.json').read_text())
core=Path('/accepted')/result['outputs']['core']['path']
if req['contract_id'].startswith('cell_qc/'):
    count_mask,totals=sc.pp.filter_cells(adata,min_counts=req['parameters']['min_counts'],inplace=False)
    gene_mask,genes=sc.pp.filter_cells(adata,min_genes=req['parameters']['min_genes'],inplace=False)
    observed=pd.read_csv(core,sep='\t',dtype={'object_id':str})
    assert observed['object_id'].tolist()==adata.obs_names.tolist()
    np.testing.assert_allclose(observed.total_counts,totals,rtol=0,atol=1e-8)
    np.testing.assert_array_equal(observed.n_genes,genes)
    expected=count_mask & gene_mask
    found=observed.keep.astype(str).str.lower().isin(['true','1']).to_numpy()
    np.testing.assert_array_equal(found,expected)
    maximum=0.0
else:
    sc.pp.normalize_total(adata,target_sum=req['parameters']['target_sum'])
    sc.pp.log1p(adata)
    observed=ad.read_h5ad(core)
    assert observed.obs_names.tolist()==adata.obs_names.tolist()
    assert observed.var_names.tolist()==adata.var_names.tolist()
    delta=observed.X-adata.X
    maximum=float(np.max(np.abs(delta.data))) if sparse.issparse(delta) and delta.nnz else 0.0 if sparse.issparse(delta) else float(np.max(np.abs(delta)))
    assert maximum<=1e-6,maximum
receipt={'status':'passed','scanpy':sc.__version__,'contract_id':req['contract_id'],
         'observations':adata.n_obs,'features':adata.n_vars,'max_absolute_difference':maximum,
         'scope':'direct original-package calls in the same fixed software environment; not independent environment reconstruction'}
Path('/reference').mkdir(exist_ok=True)
Path('/reference/comparison.json').write_text(json.dumps(receipt,indent=2))
print(json.dumps(receipt))
