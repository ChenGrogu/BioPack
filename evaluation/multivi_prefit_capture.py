"""Container-only failure diagnosis. Stop at train entry; perform no fitting."""
import hashlib
import json
import os
from pathlib import Path
import pickle
import runpy
import sys

mode,request_file,destination=sys.argv[1:]
destination=Path(destination)


class Captured(BaseException):
    pass


def digest(value):
    return hashlib.sha256(value).hexdigest()


def capture(frame,event,arg):
    if event!='call' or frame.f_code.co_name!='train' or frame.f_globals.get('__name__')!='scvi.model._multivi':return
    sys.setprofile(None)
    import numpy as np
    import random
    import torch
    from scipy import sparse
    model=frame.f_locals['self']
    def array(a):
        a=np.asarray(a)
        return dict(shape=list(a.shape),dtype=str(a.dtype),sha256=digest(a.tobytes(order='C')))
    matrices={}
    for name,a in model.adata.mod.items():
        x=sparse.csr_matrix(a.X)
        logical=x.copy();logical.sum_duplicates();logical.sort_indices();logical.eliminate_zeros()
        matrices[name]=dict(shape=list(a.shape),obs=digest('\n'.join(a.obs_names).encode()),
            var=digest('\n'.join(a.var_names).encode()),
            physical={key:array(getattr(x,key)) for key in ('data','indices','indptr')},
            canonical={key:array(getattr(logical,key)) for key in ('data','indices','indptr')})
    record=dict(status='captured_before_training_not_analysis',mode=mode,
        rng=dict(torch=array(torch.get_rng_state().cpu().numpy()),
                 numpy=digest(pickle.dumps(np.random.get_state(),protocol=4)),
                 python=digest(pickle.dumps(random.getstate(),protocol=4))),
        initialized_parameters={key:array(t.detach().cpu().numpy()) for key,t in model.module.state_dict().items()},
        matrices=matrices,scvi_summary=dict(model.summary_stats),
        threads=torch.get_num_threads(),interop_threads=torch.get_num_interop_threads(),
        deterministic_algorithms=torch.are_deterministic_algorithms_enabled(),
        float32_matmul_precision=torch.get_float32_matmul_precision(),
        environment={key:os.environ.get(key) for key in ('PYTHONHASHSEED','OMP_NUM_THREADS','OPENBLAS_NUM_THREADS')},
        training_performed=False,analysis_acceptance=False)
    (destination/'prefit.json').write_text(json.dumps(record,indent=2,default=str),encoding='utf8')
    raise Captured()


sys.setprofile(capture)
try:
    if mode=='reference':
        sys.argv=['/code/multivi_original_full.py',request_file,str(destination)]
        runpy.run_path('/code/multivi_original_full.py',run_name='__main__')
    elif mode=='adapter':
        sys.path.insert(0,'/opt/biopack')
        from biopack.validation import validate_inputs
        from generated_adapter import run
        request=json.loads(Path(request_file).read_text())
        _,data=validate_inputs(request,Path(request_file).parent)
        run(request,data,destination)
    else:raise ValueError('Unknown diagnostic mode')
except Captured:
    print('Captured unmodified entrypoint state before fitting',flush=True)
finally:
    sys.setprofile(None)
if not (destination/'prefit.json').is_file():raise RuntimeError('No pre-training capture produced')
