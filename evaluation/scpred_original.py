"""Serialize fixed observations for an independent native R reference call."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import anndata as ad
import pandas as pd
from scipy import sparse,io


def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        while b:=f.read(8*1024**2):h.update(b)
    return h.hexdigest()


def main(request,output):
    req=json.loads(request.read_text());output.mkdir(exist_ok=True,parents=True);data={}
    for role in ['reference','query']:
        d=req['inputs'][role];p=request.parent/Path(d['path']).name;assert digest(p)==d['sha256']
        a=ad.read_h5ad(p);x=a.X if d['layer']=='X' else a.layers[d['layer']];data[role]=a
        io.mmwrite(output/(role+'.mtx'),sparse.csc_matrix(x.T))
        (output/(role+'_cells.txt')).write_text('\n'.join(a.obs_names)+'\n')
    ref,qry=data['reference'],data['query'];assert ref.var_names.equals(qry.var_names)
    assert not any('_' in n or '|' in n for n in ref.var_names),'Seurat feature-name replacement requires explicit reviewed reversible conversion'
    (output/'features.txt').write_text('\n'.join(ref.var_names)+'\n')
    pd.DataFrame({'object_id':ref.obs_names,'label':ref.obs.label.to_numpy()}).to_csv(output/'labels.tsv',sep='\t',index=False)
    script=Path(__file__).with_suffix('.R');cmd=['Rscript','--vanilla',str(script),str(output),str(req['execution']['seed'])]
    subprocess.run(cmd,check=True)
    t=pd.read_csv(output/'reference.tsv',sep='\t');assert t.object_id.tolist()==qry.obs_names.tolist()
    (output/'receipt.json').write_text(json.dumps(dict(status='passed',command=cmd,script_sha256=digest(__file__),r_sha256=digest(script),
        request_sha256=digest(request),reference_sha256=digest(output/'reference.tsv'),reference_cells=ref.n_obs,query_cells=qry.n_obs,common_genes=qry.n_vars,
        scope='All fixed reference/query observations; reference-only native dispersion HVG (2000) / PCA 50, default native SVM radial 5-fold 3-level tuning and Harmony 20; seed from request. No repeated normalization or evaluation labels.'),indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('request',type=Path);p.add_argument('output',type=Path);a=p.parse_args();main(a.request,a.output)
