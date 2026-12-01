"""Independent original Scanpy workflow; run only inside the analysis container.

This script is frozen before generation and never supplied to the packaging LLM.
"""
import os
for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMBA_NUM_THREADS'):
    os.environ[name] = '1'
import argparse
import json
from pathlib import Path
import random
import time
import anndata as ad
import numpy as np
import pandas as pd
import scanpy as sc
from scipy import sparse
from threadpoolctl import threadpool_limits


def main(request_path, output):
    req = json.loads(Path(request_path).read_text())
    desc = req['inputs']['matrix']; p = req['parameters']; seed = req['execution']['seed']
    random.seed(seed); np.random.seed(seed); sc.settings.n_jobs = 1
    out = Path(output); out.mkdir(parents=True, exist_ok=True)
    a = ad.read_h5ad(Path(request_path).parent / desc['path'])
    a.X = (a.X if desc['layer'] == 'X' else a.layers[desc['layer']]).copy()
    a.layers.clear(); a.obsm.clear(); a.obsp.clear(); a.uns.clear()
    a.layers['counts'] = a.X.copy()
    stages = []
    def stage(name, fn):
        t = time.monotonic(); fn(); stages.append({'stage':name,'seconds':time.monotonic()-t})
    with threadpool_limits(limits=1):
        stage('qc', lambda: sc.pp.calculate_qc_metrics(a,percent_top=None,log1p=False,inplace=True))
        stage('normalize', lambda: sc.pp.normalize_total(a,target_sum=p['target_sum']))
        stage('log1p', lambda: sc.pp.log1p(a))
        stage('hvg', lambda: sc.pp.highly_variable_genes(a,n_top_genes=p['n_top_genes'],flavor='seurat',subset=False))
        h = a[:,a.var.highly_variable].copy()
        stage('scale', lambda: sc.pp.scale(h,max_value=p['max_scale_value'],zero_center=True))
        stage('pca', lambda: sc.pp.pca(h,n_comps=p['n_pcs'],svd_solver='arpack',random_state=seed))
        a.obsm['X_pca'] = h.obsm['X_pca'].copy()
        stage('neighbors', lambda: sc.pp.neighbors(a,n_neighbors=p['n_neighbors'],n_pcs=p['n_pcs'],use_rep='X_pca',method='umap',metric='euclidean',random_state=seed))
        stage('leiden', lambda: sc.tl.leiden(a,resolution=p['resolution'],random_state=seed,key_added='leiden',flavor='igraph',directed=False,n_iterations=2,use_weights=True))
        stage('umap', lambda: sc.tl.umap(a,min_dist=p['umap_min_dist'],spread=1.0,init_pos='spectral',random_state=seed))
        stage('markers', lambda: sc.tl.rank_genes_groups(a,'leiden',method='wilcoxon',use_raw=False,n_genes=p['n_markers'],pts=True,tie_correct=False,reference='rest',corr_method='benjamini-hochberg'))
    pd.DataFrame({'object_id':a.obs_names,'cluster':a.obs.leiden.astype(str),
        'total_counts':a.obs.total_counts.to_numpy(),'n_genes_by_counts':a.obs.n_genes_by_counts.to_numpy()}).to_csv(out/'clusters.tsv',sep='\t',index=False)
    m = sc.get.rank_genes_groups_df(a,group=None).rename(columns={'group':'cluster','names':'gene','scores':'score'})
    m['rank'] = m.groupby('cluster',observed=True).cumcount()+1
    m[['cluster','rank','gene','score','logfoldchanges','pvals','pvals_adj']].to_csv(out/'markers.tsv',sep='\t',index=False)
    a.write_h5ad(out/'analysis.h5ad',compression='gzip')
    (out/'native-stages.json').write_text(json.dumps({'scanpy':sc.__version__,'shape':list(a.shape),'stages':stages},indent=2))


if __name__ == '__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--request',required=True);parser.add_argument('--output',required=True)
    args=parser.parse_args();main(args.request,args.output)
