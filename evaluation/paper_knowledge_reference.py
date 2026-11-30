"""Frozen BEFORE adapter generation. Direct Scanpy API, never imports BioPack."""
import argparse,json,hashlib,importlib.metadata
from pathlib import Path
import numpy as np
import pandas as pd
import anndata as ad
import scanpy as sc
from scipy import sparse

def main():
    p=argparse.ArgumentParser();p.add_argument('--request',required=True);p.add_argument('--result',required=True);p.add_argument('--output',required=True);args=p.parse_args()
    request=Path(args.request);r=json.loads(request.read_text());d=r['inputs']['matrix'];a=ad.read_h5ad(request.parent/d['path']);x=a.X if d['layer']=='X' else a.layers[d['layer']]
    b=ad.AnnData(x.copy().astype(np.float64),obs=a.obs.copy(),var=a.var.copy());result=Path(args.result);core=json.loads((result/'result.json').read_text())['outputs']['core'];path=result/core['path']
    if r['contract_id'].startswith('cell_qc/'):
        expected,_=sc.pp.calculate_qc_metrics(b,percent_top=None,log1p=False,inplace=False);actual=pd.read_csv(path,sep='\t')
        np.testing.assert_array_equal(actual.object_id,a.obs_names)
        np.testing.assert_allclose(actual.total_counts,expected.total_counts,rtol=0,atol=0)
        np.testing.assert_array_equal(actual.n_genes,expected.n_genes_by_counts)
        np.testing.assert_array_equal(actual.keep,(expected.total_counts>=r['parameters']['min_counts'])&(expected.n_genes_by_counts>=r['parameters']['min_genes']))
        metric={'counts_genes_keep':'exact'}
    else:
        sc.pp.normalize_total(b,target_sum=r['parameters']['target_sum']);sc.pp.log1p(b);actual=ad.read_h5ad(path)
        np.testing.assert_array_equal(actual.obs_names,a.obs_names);np.testing.assert_array_equal(actual.var_names,a.var_names)
        diff=(sparse.csr_matrix(actual.X)-sparse.csr_matrix(b.X)).tocoo()
        expected=np.asarray(sparse.csr_matrix(b.X)[diff.row,diff.col]).ravel()
        assert np.all(np.abs(diff.data)<=1e-8+1e-6*np.abs(expected))
        metric={'max_abs_difference':float(np.abs(diff.data).max()) if diff.nnz else 0,'rtol':1e-6,'atol':1e-8}
    receipt={'status':'passed','request_sha256':hashlib.sha256(request.read_bytes()).hexdigest(),'reference_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'scanpy_version':importlib.metadata.version('scanpy'),'metric':metric,'comparison':'Direct original API, no adapter imported; same installed historical distribution'}
    Path(args.output).write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))

if __name__=='__main__':main()
