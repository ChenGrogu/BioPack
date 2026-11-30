"""Independent AnnData -> TSV reference preparation, inside the analysis container.

Uses a separate dense serialization for this bounded small-data comparison.
No BioPack imports and no adapter helper reuse.
"""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import anndata as ad
import pandas as pd
from scipy import sparse


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--request',required=True)
    parser.add_argument('--output',required=True)
    args=parser.parse_args()
    request_path=Path(args.request)
    request=json.loads(request_path.read_text())
    out=Path(args.output)
    with tempfile.TemporaryDirectory(dir='/work',prefix='direct-singler-') as temp:
        tmp=Path(temp)
        for role,filename in [('query','test.tsv'),('reference','ref.tsv')]:
            item=request['inputs'][role]
            path=Path(item['path'])
            if not path.is_absolute():path=request_path.parent/path
            obj=ad.read_h5ad(path)
            values=obj.X if item['layer']=='X' else obj.layers[item['layer']]
            if obj.n_obs*obj.n_vars>2_000_000:raise ValueError('Independent small-data reference bound exceeded')
            if sparse.issparse(values):values=values.toarray()
            pd.DataFrame(values.T,index=obj.var_names,columns=obj.obs_names).to_csv(tmp/filename,sep='\t',float_format='%.17g')
            if role=='reference':
                pd.DataFrame({'object_id':obj.obs_names,'label':obj.obs['label'].astype(str).to_numpy()}).to_csv(tmp/'labels.tsv',sep='\t',index=False)
        subprocess.run(['Rscript','--vanilla','/reference/singler_reference.R',str(tmp),str(out),str(request['execution']['seed'])],check=True)


if __name__=='__main__':main()
