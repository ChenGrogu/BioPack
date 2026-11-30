"""Independent sparse data loading for original R methods, container only.

This does not import adapters or BioPack. The original small-data reference's
dense serialization is retained separately; this full-data reference is frozen
before the corresponding full-data fits.
"""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse
from scipy.io import mmwrite


def main():
    p=argparse.ArgumentParser();p.add_argument('--request',required=True)
    p.add_argument('--output',required=True);p.add_argument('--method',choices=['singler','scmap'],required=True)
    a=p.parse_args();rp=Path(a.request);request=json.loads(rp.read_text())
    with tempfile.TemporaryDirectory(dir='/work',prefix='original-') as temp:
        root=Path(temp);features=None
        for role in ('reference','query'):
            item=request['inputs'][role];path=Path(item['path'])
            if not path.is_absolute():path=rp.parent/path
            obj=ad.read_h5ad(path);x=obj.X if item['layer']=='X' else obj.layers[item['layer']]
            if features is None:features=obj.var_names.tolist()
            assert obj.var_names.tolist()==features and obj.obs_names.is_unique
            matrix=sparse.coo_matrix(x.T,dtype=np.float64)
            mmwrite(root/(role+'.mtx'),matrix,precision=17,symmetry='general')
            pd.DataFrame({'id':obj.obs_names}).to_csv(root/(role+'.ids'),sep='\t',index=False)
            if role=='reference':
                pd.DataFrame({'label':obj.obs['label'].astype(str).to_numpy()}).to_csv(root/'labels.tsv',sep='\t',index=False)
        pd.DataFrame({'gene':features}).to_csv(root/'features.tsv',sep='\t',index=False)
        subprocess.run(['Rscript','--vanilla','/reference/annotation_native_full.R',str(root),a.output,str(request['execution']['seed']),a.method],check=True)


if __name__=='__main__':main()
