"""Run only in the native container. Independent direct upstream call, no adapter."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse


def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        while block:=f.read(2**20):h.update(block)
    return h.hexdigest()


def main():
    request=Path(sys.argv[1]);output=Path(sys.argv[2]);req=json.loads(request.read_text());d=req['inputs']['matrix']
    source=request.parent/d['path'];assert digest(source)==d['sha256']
    a=ad.read_h5ad(source);x=a.X if d['layer']=='X' else a.layers[d['layer']]
    assert a.n_obs*a.n_vars<=20_000_000
    y=x.toarray() if sparse.issparse(x) else np.asarray(x)
    assert np.isfinite(y).all() and (y>=0).all() and (y==np.floor(y)).all()
    pd.DataFrame(y.T,index=a.var_names,columns=a.obs_names).to_csv(output/'counts.tsv',sep='\t')
    a.obs.to_csv(output/'samples.tsv',sep='\t')
    (output/'covariates.txt').write_text('\n'.join(req['parameters']['categorical_covariates']))
    c=req['parameters']['contrast'];script=Path(__file__).with_suffix('.R')
    command=['Rscript','--vanilla',str(script),str(output/'counts.tsv'),str(output/'samples.tsv'),
        str(output/'native-result.tsv'),c['denominator'],c['numerator'],str(output/'covariates.txt'),str(req['execution']['seed'])]
    subprocess.run(command,check=True)
    result=pd.read_csv(output/'native-result.tsv',sep='\t')
    assert result.name.astype(str).tolist()==a.var_names.tolist()
    (output/'receipt.json').write_text(json.dumps(dict(status='passed_native_qualification',version='1.18.0',
        samples=a.n_obs,features=a.n_vars,nonzero=int(np.count_nonzero(y)),
        request_sha256=digest(request),input_sha256=digest(source),result_sha256=digest(output/'native-result.tsv'),
        python_sha256=digest(__file__),r_sha256=digest(script),command=command,
        parameters=dict(size_factors='ratio',max_lfc='Inf',overdispersion_shrinkage=True,ridge_penalty=0,
            BH_scope='all supplied features',additional_filtering=False,seed=req['execution']['seed']),
        finite_effects=int(np.isfinite(result.lfc).sum()),finite_pvalues=int(np.isfinite(result.pval).sum()),
        adapter_written=False,automatic_onboarding='not_run',original_method_fidelity='not_run_no_adapter'),indent=2))


if __name__=='__main__':main()
