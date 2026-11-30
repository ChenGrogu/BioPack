"""Measured paired RNA/insertion-count data and a joint undirected neighborhood graph."""
import anndata as ad
import numpy as np
from pathlib import Path
from scipy import sparse
from biopack.common import require,resolve,sha256
from biopack.validation import matrix,table,ids
from biopack.atac_representation import validate_input as atac_input


def check_pairs(rna,atac,pairs,declaration):
    ids(pairs.rna_id,'paired RNA IDs');ids(pairs.atac_id,'paired ATAC IDs')
    require(set(pairs.rna_id)==set(rna.obs_names) and set(pairs.atac_id)==set(atac.obs_names),'E_PAIRING','Complete one-to-one measured mapping required')
    aligned=pairs.set_index('rna_id').loc[rna.obs_names];ar=atac.obs.loc[aligned.atac_id]
    require(np.array_equal(rna.obs.sample_id.astype(str),aligned.sample_id) and np.array_equal(ar.sample_id.astype(str),aligned.sample_id),'E_PAIRING','Sample conflict')
    for field in ('source_cell_id','capture_id'):
        present=field in rna.obs and field in atac.obs
        require(present or declaration!='source_verified','E_PAIRING','Verified source identity fields missing')
        if present:
            rv=rna.obs[field];av=ar[field]
            require(rv.notna().all() and av.notna().all() and rv.astype(str).str.strip().ne('').all() and av.astype(str).str.strip().ne('').all(),'E_PAIRING','Empty source identity')
            require(np.array_equal(rv.astype(str),av.astype(str)),'E_PAIRING','Pair contradicts '+field)
    for obj in (rna,atac):
        if {'source_cell_id','capture_id'}<=set(obj.obs):
            require(not obj.obs[['source_cell_id','capture_id']].duplicated().any(),'E_PAIRING','Duplicate source identity')
    return aligned


def validate_input(request,base):
    d=request['inputs']['rna'];p=resolve(base,d['path'])
    require(p.is_file() and sha256(p)==d['sha256'],'E_CHECKSUM','RNA input missing or changed')
    rna,x=matrix(d,base)
    require((np.asarray(x.sum(axis=1)).ravel()>0).all(),'E_ZERO_LIBRARY','Zero RNA library')
    atac,y=atac_input(dict(request,inputs={'matrix':request['inputs']['atac']}),base)['matrix']
    require(d['species']==request['inputs']['atac']['species'],'E_SEMANTICS','Species conflict')
    params=request['parameters']
    require(params['n_components']<min(rna.n_obs,params['n_rna_features']) and params['n_rna_features']<=rna.n_vars,'E_PARAMETER','RNA dimensions/features unsupported')
    require(params['n_neighbors']<rna.n_obs,'E_PARAMETER','Too many neighbors')
    d=request['inputs']['pairs'];p=resolve(base,d['path'])
    require(p.is_file() and sha256(p)==d['sha256'],'E_CHECKSUM','Pairing table missing or changed')
    pairs=table(p,['rna_id','atac_id','sample_id']);check_pairs(rna,atac,pairs,d['pairing'])
    return {'rna':(rna,x),'atac':(atac,y),'pairs':pairs}


def validate_output(request,loaded,output,base):
    p=resolve(base,output['path'])
    require(p.is_relative_to(Path(base).resolve()) and p.is_file(),'E_OUTPUT','Graph missing or outside result folder')
    require(sha256(p)==output['sha256'],'E_OUTPUT','Changed graph')
    a=ad.read_h5ad(p);r=loaded['rna'][0];pairs=loaded['pairs'].set_index('rna_id').loc[r.obs_names]
    require(a.shape==(r.n_obs,r.n_obs) and a.obs_names.equals(r.obs_names) and list(a.var_names)==list(r.obs_names),'E_OUTPUT','Graph axes/IDs differ')
    require(sparse.issparse(a.X),'E_OUTPUT','Joint graph must remain sparse')
    g=a.X.tocsr();require(g.nnz>0 and np.isfinite(g.data).all() and (g.data>=0).all(),'E_OUTPUT','Invalid graph weights')
    delta=g-g.T;require(not delta.nnz or np.max(np.abs(delta.data))<=1e-6,'E_OUTPUT','Undirected graph is asymmetric')
    require(np.all(np.asarray(g.sum(axis=1)).ravel()>0),'E_OUTPUT','Empty graph row')
    require({'rna_id','atac_id','sample_id','cluster'}<=set(a.obs),'E_OUTPUT','Missing object correspondence or clusters')
    require(list(a.obs.rna_id)==list(r.obs_names) and list(a.obs.atac_id)==list(pairs.atac_id) and list(a.obs.sample_id)==list(pairs.sample_id),'E_OUTPUT','Pairing differs')
    require(a.obs.cluster.notna().all() and a.obs.cluster.astype(str).str.strip().ne('').all(),'E_OUTPUT','Missing cluster label')
    umap=a.obsm.get('joint_umap');require(umap is not None and umap.shape==(r.n_obs,2) and np.isfinite(umap).all(),'E_OUTPUT','Missing/nonfinite joint 2-D coordinates')
    meta=a.uns.get('biopack',{})
    for k,v in {'semantic_type':'joint_neighborhood_graph','scale':'affinity','modality':'rna_atac','source_contract_id':request['contract_id'],'pairing':request['inputs']['pairs']['pairing']}.items():
        require(meta.get(k)==v,'E_OUTPUT','Graph metadata differs: '+k)
    for role in ('rna','atac','pairs'):
        require(meta.get(role+'_sha256')==request['inputs'][role]['sha256'],'E_OUTPUT','Missing input provenance: '+role)
    return True
