"""Independent original Tangram call; frozen before adapter generation.

CPU base cells mapping only. No BioPack adapter/validator imports.
Comparison tolerances fixed here: atol=1e-5, rtol=1e-4.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--request',required=True)
    parser.add_argument('--source',required=True)
    parser.add_argument('--output',required=True)
    parser.add_argument('--candidate',required=True)
    args=parser.parse_args()
    import anndata as ad
    import numpy as np
    from scipy import sparse
    import torch
    source=Path(args.source)
    sys.path.insert(0,str(source))
    import tangram as tg
    assert Path(tg.__file__).resolve().is_relative_to(source.resolve())
    request_path=Path(args.request);request=json.loads(request_path.read_text())
    def load(role):
        descriptor=request['inputs'][role]
        path=request_path.parent/descriptor['path']
        assert hashlib.sha256(path.read_bytes()).hexdigest()==descriptor['sha256']
        a=ad.read_h5ad(path)
        x=a.X if descriptor['layer']=='X' else a.layers[descriptor['layer']]
        result=ad.AnnData(sparse.csr_matrix(x),obs=a.obs.copy(),var=a.var.copy())
        return result
    cells=load('single_cell');spots=load('spatial')
    # Base mapping does not use coordinate-neighborhood penalties. New work objects
    # contain counts and identities only; original files are left untouched.
    torch.set_num_threads(request['execution']['cpus'])
    tg.pp_adatas(cells,spots,genes=None,gene_to_lowercase=False)
    result=tg.map_cells_to_space(cells,spots,mode='cells',device='cpu',
        num_epochs=request['parameters']['max_epochs'],
        density_prior=request['parameters']['density_prior'],
        random_state=request['execution']['seed'],verbose=False)
    candidate=ad.read_h5ad(args.candidate)
    assert list(result.obs_names)==list(candidate.obs_names)
    assert list(result.var_names)==list(candidate.var_names)
    x=np.asarray(result.X);y=candidate.X.toarray() if sparse.issparse(candidate.X) else np.asarray(candidate.X)
    passed=bool(np.allclose(x,y,atol=1e-5,rtol=1e-4))
    out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    result.write_h5ad(out/'reference.h5ad')
    report={'status':'passed' if passed else 'failed','atol':1e-5,'rtol':1e-4,
        'max_abs_error':float(np.max(np.abs(x-y))),
        'entrypoint':'tangram.pp_adatas + tangram.map_cells_to_space',
        'request_sha256':hashlib.sha256(request_path.read_bytes()).hexdigest(),
        'mapping_source_sha256':hashlib.sha256((source/'tangram/mapping_utils.py').read_bytes()).hexdigest(),
        'shape':list(x.shape),'seed':request['execution']['seed'],
        'scope':'Independent original-method numeric comparison on supplied input; not biological accuracy'}
    (out/'comparison.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report));assert passed,'Original method and adapter outputs differ'

if __name__=='__main__': main()
