"""Complete measured RNA/ATAC-presence pairs with verifiable identity consistency."""
from pathlib import Path
import anndata as ad
import numpy as np
from scipy import sparse
from biopack.common import require,resolve,sha256
from biopack.validation import matrix,table,ids
from biopack.atac_binary import validate_input as atac_input


def validate_input(request,base):
    d=request['inputs']['rna'];p=resolve(base,d['path']);require(p.is_file(),'E_INPUT_MISSING','RNA input')
    require(sha256(p)==d['sha256'],'E_CHECKSUM','RNA checksum');rna,x=matrix(d,base)
    require((np.asarray(x.sum(axis=1)).ravel()>0).all(),'E_ZERO_LIBRARY','Zero RNA library')
    atac,y=atac_input(dict(request,inputs={'matrix':request['inputs']['atac']}),base)['matrix']
    require(d['species']==request['inputs']['atac']['species'],'E_SEMANTICS','Species conflict')
    d=request['inputs']['pairs'];p=resolve(base,d['path']);require(p.is_file(),'E_INPUT_MISSING','Explicit mapping required')
    require(sha256(p)==d['sha256'],'E_CHECKSUM','Mapping checksum');pairs=table(p,['rna_id','atac_id','sample_id'])
    ids(pairs.rna_id,'paired RNA IDs');ids(pairs.atac_id,'paired ATAC IDs')
    require(set(pairs.rna_id)==set(rna.obs_names) and set(pairs.atac_id)==set(atac.obs_names),'E_PAIRING','Complete one-to-one measured mapping required')
    aligned=pairs.set_index('rna_id').loc[rna.obs_names];ar=atac.obs.loc[aligned.atac_id]
    require(np.array_equal(rna.obs.sample_id.astype(str),aligned.sample_id) and np.array_equal(ar.sample_id.astype(str),aligned.sample_id),'E_PAIRING','Sample conflict')
    for field in ('source_cell_id','capture_id'):
        present=field in rna.obs and field in atac.obs
        require(present or d['pairing']!='source_verified','E_PAIRING','Source-verified mapping requires source_cell_id and capture_id in both modalities')
        if present:
            rv=rna.obs[field];av=ar[field]
            require(rv.notna().all() and av.notna().all() and rv.astype(str).str.strip().ne('').all() and av.astype(str).str.strip().ne('').all(),'E_PAIRING','Missing source identity')
            require(np.array_equal(rv.astype(str),av.astype(str)),'E_PAIRING','Pair contradicts '+field)
    for a in (rna,atac):
        if {'source_cell_id','capture_id'}<=set(a.obs):require(not a.obs[['source_cell_id','capture_id']].duplicated().any(),'E_PAIRING','Source identity duplicated within capture')
    return {'rna':(rna,x),'atac':(atac,y),'pairs':pairs}


def validate_output(request,loaded,output,base):
    p=resolve(base,output['path']);require(p.is_relative_to(Path(base).resolve()) and p.is_file(),'E_OUTPUT','Core output outside results or absent')
    require(sha256(p)==output['sha256'],'E_OUTPUT','Changed output')
    a=ad.read_h5ad(p);r=loaded['rna'][0];pairs=loaded['pairs'].set_index('rna_id').loc[r.obs_names]
    require(a.shape==(r.n_obs,request['parameters']['n_components']) and a.obs_names.equals(r.obs_names),'E_OUTPUT','Joint embedding dimensions/IDs differ')
    require({'rna_id','atac_id','sample_id'}<=set(a.obs),'E_OUTPUT','Missing correspondence')
    require(list(a.obs.rna_id)==list(r.obs_names) and list(a.obs.atac_id)==list(pairs.atac_id) and list(a.obs.sample_id)==list(pairs.sample_id),'E_OUTPUT','Changed pairing')
    require(list(a.var_names)==[f'dimension_{i+1}' for i in range(a.n_vars)],'E_OUTPUT','Dimension identities differ')
    v=a.X.data if sparse.issparse(a.X) else np.asarray(a.X)
    require(np.isfinite(v).all() and np.any(v!=0),'E_OUTPUT','Invalid embedding')
    meta=a.uns.get('biopack',{})
    require(meta.get('semantic_type')=='joint_embedding' and meta.get('source_contract_id')==request['contract_id'],'E_OUTPUT','Wrong output meaning')
    require(meta.get('pairing')==request['inputs']['pairs']['pairing'],'E_OUTPUT','Pairing assertion changed')
    for role in ('rna','atac','pairs'):require(meta.get(role+'_sha256')==request['inputs'][role]['sha256'],'E_OUTPUT','Missing provenance '+role)
    return True
