"""Native MultiVI training and joint embedding, with disclosed feature prevalence filtering."""
import json
import math
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse
from biopack.common import sha256,require


def run(request,loaded,output):
    import mudata as md
    import scvi
    import scanpy as sc
    import torch
    seed=request['execution']['seed'];scvi.settings.seed=seed;scvi.settings.dl_num_workers=0
    torch.set_num_threads(request['execution']['cpus']);torch.use_deterministic_algorithms(True)
    r,rx=loaded['rna'];a,ax=loaded['atac'];pairs=loaded['pairs'].set_index('rna_id').loc[r.obs_names]
    ix=a.obs_names.get_indexer(pairs.atac_id);require((ix>=0).all(),'E_PAIRING','Missing ATAC identity')
    modalities={};features={};p=request['parameters'];minimum=math.ceil(r.n_obs*p['feature_min_cell_fraction'])
    for role,x,var in [('rna',rx,r.var),('atac',ax[ix],a.var)]:
        obj=ad.AnnData(sparse.csr_matrix(x,dtype=np.float32),obs=pd.DataFrame(index=r.obs_names),var=var.copy())
        sc.pp.filter_genes(obj,min_cells=minimum)
        require(obj.n_vars>p['n_components'] and (np.asarray(obj.X.sum(axis=1)).ravel()>0).all(),'E_FEATURES','Prevalence filter leaves insufficient features or zero-library cells')
        obj.var.to_csv(output/(role+'_features.tsv'),sep='\t',index_label='feature_id');features[role]=obj.n_vars;modalities[role]=obj
    m=md.MuData(modalities)
    scvi.model.MULTIVI.setup_mudata(m,modalities={'rna_layer':'rna','atac_layer':'atac'})
    model=scvi.model.MULTIVI(m,n_genes=features['rna'],n_regions=features['atac'],n_latent=p['n_components'])
    model.train(max_epochs=p['max_epochs'],accelerator='cpu',devices=1,train_size=0.9,validation_size=0.1,
        batch_size=128,early_stopping=True,check_val_every_n_epoch=1,enable_progress_bar=False,logger=False,
        default_root_dir=str(output/'training'),deterministic=True)
    z=model.get_latent_representation(give_mean=True)
    obs=pd.DataFrame({'rna_id':r.obs_names,'atac_id':list(pairs.atac_id),'sample_id':list(pairs.sample_id)},index=r.obs_names)
    result=ad.AnnData(np.asarray(z),obs=obs,var=pd.DataFrame(index=[f'dimension_{i+1}' for i in range(z.shape[1])]))
    result.uns['biopack']=dict(semantic_type='joint_embedding',source_contract_id=request['contract_id'],pairing=request['inputs']['pairs']['pairing'],
        pairing_scope='Input provenance/identity consistency; not independent biological authentication',**{role+'_sha256':request['inputs'][role]['sha256'] for role in request['inputs']})
    result.write_h5ad(output/'embedding.h5ad');model.save(str(output/'model'),overwrite=False,save_anndata=False)
    history={name:frame.to_dict(orient='split') for name,frame in model.history.items()}
    (output/'training-history.json').write_text(json.dumps(history,allow_nan=False,default=float))
    transforms=[dict(operation='explicit_pairing_reorder',order='RNA input IDs',source='pairs.tsv'),
        dict(operation='scanpy.pp.filter_genes',meaning='Separate prevalence selection of measured RNA genes and measured ATAC regions; not RNA-HVG reuse or downsampled cells',min_cells=minimum,feature_min_cell_fraction=p['feature_min_cell_fraction'],retained_features=features),
        dict(operation='scvi.model.MULTIVI',version=scvi.__version__,max_epochs=p['max_epochs'],early_stopping=True,batch_size=128,train_fraction=0.9,validation_fraction=0.1,device='cpu',n_latent=p['n_components'],all_cells_embedded=True)]
    return dict(path='embedding.h5ad',format='h5ad',semantic_type='joint_embedding',sha256=sha256(output/'embedding.h5ad')),transforms
