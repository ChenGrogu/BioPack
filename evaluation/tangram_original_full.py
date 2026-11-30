"""Independent original-source call; no adapter or BioPack validator imports."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse
import torch


request=Path(sys.argv[1]);out=Path(sys.argv[2]);req=json.loads(request.read_text())
original=Path('/opt/biopack/tangram_mapping_utils.original.py')
assert hashlib.sha256(original.read_bytes()).hexdigest()=='3aaddf186006bdeed336bb013a2bfc152417872c9e1ebd9b7480a7708bdacdd1'
spec=importlib.util.spec_from_file_location('tangram.original_reference',original)
native=importlib.util.module_from_spec(spec);spec.loader.exec_module(native)
# The unedited original dense branch has an ndarray.toarray API error.
# Independent physical workaround: pass native cluster summaries as CSR.
aggregate=native.adata_to_cluster_expression
def csr_aggregate(*args,**kwargs):
    value=aggregate(*args,**kwargs);dense=np.asarray(value.X);value.X=sparse.csr_matrix(dense)
    np.testing.assert_array_equal(value.X.toarray(),dense)
    return value
native.adata_to_cluster_expression=csr_aggregate
data=[]
for role in ('reference','spatial'):
    d=req['inputs'][role];a=ad.read_h5ad(request.parent/d['path']);x=a.X if d['layer']=='X' else a.layers[d['layer']]
    data.append(ad.AnnData(sparse.csr_matrix(x),obs=a.obs[['label'] if role=='reference' else ['sample_id']].copy(),var=pd.DataFrame(index=a.var_names)))
a,b=data;genes=pd.read_csv(request.parent/req['inputs']['training_features']['path'],sep='\t',dtype=str).feature_id.tolist()
torch.set_num_threads(req['execution']['cpus']);torch.use_deterministic_algorithms(True)
native.pp_adatas(a,b,genes=genes,gene_to_lowercase=False)
for item in (a,b):item.uns['training_genes']=sorted(genes)
p=req['parameters'];result=native.map_cells_to_space(a,b,mode='clusters',cluster_label='label',device='cpu',
    learning_rate=p['learning_rate'],num_epochs=p['max_epochs'],scale=True,density_prior=p['density_prior'],random_state=req['execution']['seed'],verbose=True)
result.write_h5ad(out/'reference.h5ad',compression='gzip')
(out/'reference-record.json').write_text(json.dumps(dict(original_source_sha256=hashlib.sha256(original.read_bytes()).hexdigest(),adapter_imported=False,
    compatibility='Native cluster summary to exact CSR physical representation; original source unedited',training_gene_order=sorted(genes),epochs=p['max_epochs']),indent=2))
