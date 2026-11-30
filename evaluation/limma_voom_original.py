"""Direct native reference preparation before heldout model generation."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import anndata as ad
import pandas as pd
from scipy import sparse


def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        while b:=f.read(8*1024**2):h.update(b)
    return h.hexdigest()


def main(request,output):
    output.mkdir(exist_ok=True,parents=True)
    req=json.loads(request.read_text());desc=req['inputs']['matrix']
    source=request.parent/Path(desc['path']).name
    assert digest(source)==desc['sha256']
    a=ad.read_h5ad(source);x=a.layers[desc['layer']]
    # Small sample count, all genes: explicit matrix export for native R.
    counts=pd.DataFrame(x.toarray() if sparse.issparse(x) else x,index=a.obs_names,columns=a.var_names)
    assert (counts.values>=0).all() and (counts.values%1==0).all()
    counts.T.to_csv(output/'counts.tsv',sep='\t');a.obs.to_csv(output/'samples.tsv',sep='\t')
    (output/'covariates.txt').write_text('\n'.join(req['parameters']['categorical_covariates']))
    c=req['parameters']['contrast'];assert c['column']=='condition'
    script=Path(__file__).with_suffix('.R')
    cmd=['Rscript','--vanilla',str(script),str(output/'counts.tsv'),str(output/'samples.tsv'),str(output/'reference.tsv'),c['denominator'],c['numerator'],str(output/'covariates.txt')]
    subprocess.run(cmd,check=True)
    t=pd.read_csv(output/'reference.tsv',sep='\t',index_col=0)
    assert t.index.astype(str).tolist()==a.var_names.tolist() and len(t)==a.n_vars
    (output/'receipt.json').write_text(json.dumps(dict(status='passed',command=cmd,request_sha256=digest(request),input_sha256=digest(source),
        script_sha256=digest(__file__),r_sha256=digest(script),reference_sha256=digest(output/'reference.tsv'),samples=a.n_obs,genes=a.n_vars,
        versions={'limma':'3.62.2','edgeR':'4.4.2'},parameters={'TMM':True,'voom_span':0.5,'voom_normalize_method':'none','ebayes_trend':False,'ebayes_robust':False,'BH_scope':'all input genes','additional_feature_filtering':False},
        original_method_fidelity='not_run_until_generated_adapter_exists'),indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('request',type=Path);p.add_argument('output',type=Path);a=p.parse_args();main(a.request,a.output)
