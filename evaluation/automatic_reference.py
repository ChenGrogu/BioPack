"""Independent reference fixed before generation. Development, not heldout evaluation.
PCA compares distances to ignore arbitrary component signs, rtol=1e-7/atol=1e-9.
Agglomeration requires identical partitions (ARI=1). Never imports adapters.
"""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
import anndata as ad
from scipy.spatial.distance import pdist
from sklearn.cluster import AgglomerativeClustering
from sklearn.decomposition import PCA
from sklearn.metrics import adjusted_rand_score
from biopack.common import read_json,sha256,write_json

def compare(request,result,method):
    req=read_json(request); desc=req['inputs']['matrix']; a=ad.read_h5ad(Path(request).parent/desc['path'])
    x=a.X if desc['layer']=='X' else a.layers[desc['layer']]; p=req['parameters']
    core=read_json(Path(result)/'result.json')['outputs']['core']; path=Path(result)/core['path']
    if method=='agglomerative':
        original=AgglomerativeClustering(n_clusters=p['n_clusters']).fit_predict(x.toarray() if hasattr(x,'toarray') else x)
        score=adjusted_rand_score(original,pd.read_csv(path,sep='\t').cluster); assert score==1.0,score
        metric={'adjusted_rand_index':score}
    else:
        original=PCA(n_components=p['n_components'],svd_solver='arpack',random_state=p['seed']).fit_transform(x)
        actual=ad.read_h5ad(path).X
        np.testing.assert_allclose(pdist(actual),pdist(original),rtol=1e-7,atol=1e-9)
        metric={'pairwise_distances':'allclose','rtol':1e-7,'atol':1e-9}
    return {'status':'passed','request_sha256':sha256(request),'independent_reference_sha256':sha256(__file__),'metric':metric,'data_scope':'development integration, not held-out evaluation'}

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--request',required=True); p.add_argument('--result',required=True); p.add_argument('--method',choices=['pca','agglomerative'],required=True); p.add_argument('--output',required=True); args=p.parse_args()
    try: record=compare(args.request,args.result,args.method)
    except Exception as exc: record={'status':'failed','error':str(exc),'independent_reference_sha256':sha256(__file__)}
    write_json(args.output,record); print(record)
