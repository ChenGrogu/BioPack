"""Independent direct reference: H5AD -> COO triples -> native R, no adapter."""
from pathlib import Path
import json
import subprocess
import sys
import anndata as ad
import numpy as np
from scipy import sparse

req=Path(sys.argv[1]);out=Path(sys.argv[2]);request=json.loads(req.read_text())
d=request['inputs']['matrix'];a=ad.read_h5ad(req.parent/d['path'])
x=sparse.coo_matrix(a.X if d['layer']=='X' else a.layers[d['layer']])
np.savetxt(out/'triples.tsv',np.column_stack([x.row+1,x.col+1,x.data]),fmt='%d',delimiter='\t')
(out/'cells.txt').write_text('\n'.join(a.obs_names)+'\n')
subprocess.run(['Rscript','--vanilla','/reference/atac_reference_signac.R',str(out),str(a.n_obs),
                str(a.n_vars),str(request['parameters']['n_components']),str(request['execution']['seed'])],check=True)
