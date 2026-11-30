"""Independent native read-H5AD and spectral call; no BioPack/adapter import."""
import importlib.metadata
import json
from pathlib import Path
import sys
import anndata
import pandas
import snapatac2

assert importlib.metadata.version('snapatac2')=='2.8.0'
request_path=Path(sys.argv[1]);request=json.loads(request_path.read_text())
d=request['inputs']['matrix'];a=anndata.read_h5ad(request_path.parent/d['path'])
if d['layer']!='X':a.X=a.layers[d['layer']].copy()
eigenvalues,embedding=snapatac2.tl.spectral(a,n_comps=request['parameters']['n_components'],
                    features=None,random_state=request['execution']['seed'],distance_metric='cosine',
                    sample_size=None,weighted_by_sd=False,inplace=False)
pandas.DataFrame(embedding,index=a.obs_names).to_csv(Path(sys.argv[2])/'reference.tsv',sep='\t',
                                                    index_label='object_id',float_format='%.17g')
print({name:importlib.metadata.version(name) for name in ('snapatac2','numpy','anndata','scipy')})
