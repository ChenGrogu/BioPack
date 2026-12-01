"""Independent h5ad-to-R sparse format bridge, without the tested adapter."""
import argparse,json,subprocess
from pathlib import Path
import anndata as ad
import pandas as pd
from scipy import sparse,io

def main():
    p=argparse.ArgumentParser();p.add_argument('--request',required=True);p.add_argument('--output',required=True);args=p.parse_args()
    req=json.loads(Path(args.request).read_text());out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    prep=out/'bridge';prep.mkdir()
    rna=ad.read_h5ad('/inputs/rna.h5ad');atac=ad.read_h5ad('/inputs/atac.h5ad')
    pairs=pd.read_csv('/inputs/pairs.tsv',sep='\t',dtype=str).set_index('rna_id').loc[rna.obs_names]
    order=atac.obs_names.get_indexer(pairs.atac_id);assert (order>=0).all()
    for name,a,index in [('rna',rna,None),('atac',atac,order)]:
        layer=req['inputs'][name]['layer'];x=a.X if layer=='X' else a.layers[layer]
        if index is not None:x=x[index]
        io.mmwrite(prep/(name+'.mtx'),sparse.coo_matrix(x.T))
        (prep/(name+'_features.txt')).write_text('\n'.join(a.var_names)+'\n')
    (prep/'cells.txt').write_text('\n'.join(rna.obs_names)+'\n')
    (prep/'settings.json').write_text(json.dumps(dict(req['parameters'],seed=req['execution']['seed'])))
    subprocess.run(['Rscript','--vanilla','/reference.R',str(prep),str(out)],check=True)

if __name__=='__main__':main()
