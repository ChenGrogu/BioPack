"""Independent original MultiVI script: no adapter or controller imports."""
import json
import math
from pathlib import Path
import sys
import anndata as ad
import mudata as md
import numpy as np
import pandas as pd
from scipy import sparse
import scanpy as sc
import scvi
import torch

req=json.loads(Path(sys.argv[1]).read_text());out=Path(sys.argv[2])
def input_file(role):return Path('/inputs')/req['inputs'][role]['path'].replace('\\','/').split('/')[-1]
rna=ad.read_h5ad(input_file('rna'));atac=ad.read_h5ad(input_file('atac'))
pairs=pd.read_csv(input_file('pairs'),sep='\t',dtype=str).set_index('rna_id').loc[rna.obs_names]
atac=atac[list(pairs.atac_id)].copy()
for role,a in [('rna',rna),('atac',atac)]:
    layer=req['inputs'][role]['layer'];x=a.X if layer=='X' else a.layers[layer]
    a.X=sparse.csr_matrix(x,dtype=np.float32);a.obs=pd.DataFrame(index=rna.obs_names)
    a.layers.clear();a.obsm.clear();a.uns.clear()
    threshold=int(math.ceil(req['parameters']['feature_min_cell_fraction']*a.n_obs))
    sc.pp.filter_genes(a,min_cells=threshold)
    pd.Series(a.var_names).to_csv(out/(role+'_features.txt'),index=False,header=False)
m=md.MuData({'rna':rna,'atac':atac})
scvi.settings.seed=req['execution']['seed'];scvi.settings.dl_num_workers=0
torch.set_num_threads(req['execution']['cpus']);torch.use_deterministic_algorithms(True)
scvi.model.MULTIVI.setup_mudata(m,modalities={'rna_layer':'rna','atac_layer':'atac'})
model=scvi.model.MULTIVI(m,n_genes=rna.n_vars,n_regions=atac.n_vars,n_latent=req['parameters']['n_components'])
model.train(max_epochs=req['parameters']['max_epochs'],accelerator='cpu',devices=1,train_size=0.9,validation_size=0.1,
    batch_size=128,early_stopping=True,check_val_every_n_epoch=1,enable_progress_bar=False,logger=False,default_root_dir=str(out/'training'),deterministic=True)
z=model.get_latent_representation(give_mean=True)
pd.DataFrame(z,index=rna.obs_names).to_csv(out/'reference.tsv',sep='\t',index_label='object_id')
(out/'reference-history.json').write_text(json.dumps({key:frame.to_dict(orient='split') for key,frame in model.history.items()},allow_nan=False,default=float))
(out/'record.json').write_text(json.dumps(dict(scvi_tools=scvi.__version__,torch=torch.__version__,cuda=torch.version.cuda,feature_counts=[rna.n_vars,atac.n_vars],cells=rna.n_obs,adapter_imported=False)))
