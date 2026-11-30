"""Native full-cohort pycisTopic CGS LDA reference, no BioPack imports."""
import hashlib
import importlib.metadata
import json
from pathlib import Path
import sys
import atexit
import shutil
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse
from pycisTopic.cistopic_class import CistopicObject
from pycisTopic.lda_models import run_cgs_models


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        while b:=f.read(8*1024**2): h.update(b)
    return h.hexdigest()


request=Path(sys.argv[1]);out=Path(sys.argv[2]);out.mkdir(exist_ok=True)
def preserve_ray_logs():
    for p in Path('/tmp/ray').rglob('*'):
        if p.is_file() and p.suffix in ('.log','.out','.err'):
            target=out/'ray-logs'/p.relative_to('/tmp/ray');target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(p,target)
atexit.register(preserve_ray_logs)
req=json.loads(request.read_text());d=req['inputs']['matrix'];path=request.parent/Path(d['path']).name
assert sha(path)==d['sha256']
a=ad.read_h5ad(path);x=a.X if d['layer']=='X' else a.layers[d['layer']]
assert sparse.issparse(x) and np.isin(x.data,[0,1]).all()
obj=CistopicObject(fragment_matrix=None,binary_matrix=sparse.csr_matrix(x.T,dtype=np.int32),
    cell_names=a.obs_names.tolist(),region_names=a.var_names.tolist(),cell_data=a.obs.copy(),
    region_data=a.var.copy(),path_to_fragments=None,project='published_binary_regions')
del x
# No fragment matrix is fabricated: this native workflow reads binary_matrix.
models=run_cgs_models(obj,n_topics=[req['parameters']['n_components']],n_cpu=1,n_iter=150,
    random_state=req['execution']['seed'],alpha=50,alpha_by_topic=True,eta=0.1,eta_by_topic=False,
    save_path=str(out),include_dashboard=False,_temp_dir='/tmp/ray',
    object_store_memory=1024**3,_node_ip_address='127.0.0.1')
assert len(models)==1
m=models[0];z=m.cell_topic.T.loc[a.obs_names]
assert z.shape==(a.n_obs,req['parameters']['n_components']) and np.isfinite(z.to_numpy()).all()
np.testing.assert_allclose(z.sum(axis=1),1,rtol=1e-6,atol=1e-8)
z.to_csv(out/'reference.tsv',sep='\t',index_label='object_id')
m.parameters.to_csv(out/'native-parameters.tsv',sep='\t');m.metrics.to_csv(out/'native-metrics.tsv',sep='\t')
(out/'receipt.json').write_text(json.dumps(dict(status='passed',pycistopic_version=importlib.metadata.version('pycisTopic'),
    source_commit='787ce422a37f5975b0ebb9e7b19eeaed44847501',cells=a.n_obs,regions=a.n_vars,
    request_sha256=sha(request),reference_sha256=sha(out/'reference.tsv'),script_sha256=sha(__file__),
    scope='All fixed binary observations/features; native 150 CGS iterations, one 30-topic model, native defaults and fixed seed; no custom LDA implementation',
    fragment_matrix_supplied=False,model_pickle='Native pycisTopic artifact, never loaded by controller'),indent=2))
