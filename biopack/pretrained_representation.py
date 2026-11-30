"""Input/output meaning for fixed pretrained RNA representations; no model execution."""
from pathlib import Path
import re
import anndata as ad
import numpy as np
from scipy import sparse
from biopack.common import require, resolve, sha256
from biopack.validation import matrix, ids


def validate_inputs(request,base):
    d=request['inputs']['matrix'];path=resolve(base,d['path'])
    require(path.is_file(),'E_INPUT_MISSING','Count matrix missing')
    require(sha256(path)==d['sha256'],'E_CHECKSUM','Count matrix changed')
    require(d['species']=='Homo sapiens' and d['feature_namespace']=='gene_symbol','E_SEMANTICS',
            'This profile requires human raw UMI counts with explicit gene symbols')
    require(d['normalization']=='none','E_SCALE','Pre-normalized counts are not accepted')
    a,x=matrix(d,base)
    require((np.asarray(x.sum(axis=1)).ravel()>0).all(),'E_ZERO_LIBRARY','Zero-library cells cannot be embedded')
    require(a.obs.sample_id.astype(str).str.strip().ne('').all(),'E_ID','Empty sample identity')
    return {'matrix':(a,x)}


def validate_output(request,loaded,output,base):
    path=resolve(base,output['path'])
    require(path.is_relative_to(Path(base).resolve()) and path.is_file(),'E_OUTPUT','Embedding absent or outside output directory')
    require(sha256(path)==output['sha256'],'E_OUTPUT','Embedding checksum differs')
    a=ad.read_h5ad(path);source=loaded['matrix'][0]
    ids(a.obs_names,'embedded object IDs');ids(a.var_names,'representation dimensions')
    require(list(a.obs_names)==list(source.obs_names),'E_OUTPUT','All input cells must appear exactly once in input order')
    require(1<=a.n_vars<=65536 and list(a.var_names)==[f'dimension_{i+1}' for i in range(a.n_vars)],'E_OUTPUT','Invalid model dimensions')
    require('sample_id' in a.obs and list(a.obs.sample_id.astype(str))==list(source.obs.sample_id.astype(str)),
            'E_OUTPUT','Sample identities changed')
    require(a.X is not None,'E_OUTPUT','Embedding missing')
    values=a.X.data if sparse.issparse(a.X) else np.asarray(a.X).ravel()
    require(np.isfinite(values).all(),'E_OUTPUT','Nonfinite embedding values')
    meta=a.uns.get('biopack',{})
    for key,value in dict(semantic_type='pretrained_cell_embedding',modality='rna',scale='embedding',
                          observation_unit='cell',unit='model_coordinate',evidence_kind='model_estimate',
                          axis='observations_by_dimensions').items():
        require(meta.get(key)==value,'E_OUTPUT','Embedding semantics differ: '+key)
    require(meta.get('dimensions')==a.n_vars,'E_OUTPUT','Declared embedding dimension differs')
    require(meta.get('input_sha256')==request['inputs']['matrix']['sha256'],'E_OUTPUT','Embedding input binding differs')
    for key in ('model_name','model_version','pooling','preprocessing_summary'):
        require(isinstance(meta.get(key),str) and bool(meta[key].strip()),'E_OUTPUT','Missing model provenance: '+key)
    assets=meta.get('asset_sha256')
    require(isinstance(assets,dict) and 'checkpoint' in assets and bool(assets),'E_OUTPUT','Checkpoint identity missing')
    require(all(isinstance(k,str) and k.strip() and isinstance(v,str) and re.fullmatch('[0-9a-f]{64}',v) for k,v in assets.items()),
            'E_OUTPUT','Malformed model asset hashes')
    require('input_feature_used' in a.uns,'E_OUTPUT','Feature usage audit missing')
    audit=a.uns['input_feature_used']
    require(hasattr(audit,'columns') and list(audit.columns)==['feature_id','used','mapped_id','reason'],
            'E_OUTPUT','Feature usage audit fields differ')
    require(list(audit.feature_id.astype(str))==list(source.var_names),'E_OUTPUT','Feature usage audit drops or reorders input genes')
    require(audit.used.dtype.kind=='b' and audit.used.any(),'E_OUTPUT','Feature usage mask must be Boolean and nonempty')
    require(audit.mapped_id.notna().all() and audit.reason.notna().all(),'E_OUTPUT','Missing feature mapping records')
    require(audit.loc[audit.used,'mapped_id'].astype(str).str.strip().ne('').all(),'E_OUTPUT','Used genes require an explicit model identifier')
    require(audit.reason.astype(str).str.strip().ne('').all(),'E_OUTPUT','Every feature needs a mapping/omission reason')
    return True
