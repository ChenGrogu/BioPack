"""Independent native Squidpy call; excluded from adapter generation context."""
import argparse
import json
import os
from pathlib import Path
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMBA_NUM_THREADS'):
    os.environ[key]='1'
os.environ.setdefault('NUMBA_CACHE_DIR','/tmp/numba')
import anndata as ad
import numpy as np
import pandas as pd
import squidpy as sq


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--request',required=True);parser.add_argument('--output',required=True);args=parser.parse_args()
    req=json.loads(Path(args.request).read_text());p=req['parameters'];out=Path(args.output);out.mkdir(exist_ok=True)
    a=ad.read_h5ad(Path(args.request).parent/req['inputs']['locations']['path'])
    a.obsm['spatial']=np.asarray(a.X).copy()
    labels=sorted(a.obs[p['cluster_key']].astype(str).unique())
    a.obs[p['cluster_key']]=pd.Categorical(a.obs[p['cluster_key']].astype(str),categories=labels)
    sq.gr.spatial_neighbors(a,spatial_key='spatial',coord_type='grid',n_neighs=p['n_neighbors'],n_rings=p['n_rings'],transform=None,set_diag=False,key_added='spatial')
    sq.gr.nhood_enrichment(a,cluster_key=p['cluster_key'],n_perms=p['n_perms'],numba_parallel=False,seed=req['execution']['seed'],n_jobs=1,backend='loky',show_progress_bar=False)
    stats=a.uns[p['cluster_key']+'_nhood_enrichment'];rows=[]
    for i,x in enumerate(labels):
        for j,y in enumerate(labels):
            z=float(stats['zscore'][i,j]);rows.append(dict(source_label=x,target_label=y,count=int(stats['count'][i,j]),zscore=z if np.isfinite(z) else None,test_status='tested' if np.isfinite(z) else 'zero_null_variance'))
    pd.DataFrame(rows).to_csv(out/'enrichment.tsv',sep='\t',index=False)
    g=ad.AnnData(a.obsp['spatial_connectivities'].copy(),obs=a.obs.copy(),var=pd.DataFrame(index=a.obs_names.copy()))
    g.obsp['spatial_distances']=a.obsp['spatial_distances'].copy();g.obsm['spatial']=a.obsm['spatial'].copy()
    g.write_h5ad(out/'graph.h5ad')
    (out/'native-version.json').write_text(json.dumps(dict(squidpy=sq.__version__),indent=2))


if __name__=='__main__':main()
