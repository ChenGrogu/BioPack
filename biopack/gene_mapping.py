"""Example explicitly registered RNA task plugin; no scheduler method branches."""
import anndata as ad
import numpy as np
from scipy import sparse
from biopack.common import require,resolve,sha256
from biopack.validation import matrix,table,ids

def inputs(request,base):
    for role,d in request['inputs'].items(): require(sha256(resolve(base,d['path']))==d['sha256'],'E_CHECKSUM','Input checksum mismatch: '+role)
    a,x=matrix(request['inputs']['matrix'],base)
    mapping=table(resolve(base,request['inputs']['mapping']['path']),['source_id','target_id'])
    ids(mapping.source_id,'source feature IDs'); ids(mapping.target_id,'target feature IDs')
    require(set(mapping.source_id)==set(a.var_names),'E_MAPPING','Mapping must cover exactly all input genes without loss')
    d=request['inputs']['mapping']; m=request['inputs']['matrix']
    require(d['source_namespace']==m['feature_namespace'] and d['source_version']==m['feature_version'] and d['species']==m['species'],'E_MAPPING','Mapping reference semantics differ from counts')
    return {'matrix':(a,x),'mapping':mapping.set_index('source_id').loc[a.var_names]}

def run(request,loaded,output):
    a,x=loaded['matrix']; mapping=loaded['mapping']; descriptor=request['inputs']['mapping']
    b=ad.AnnData(x.copy(),obs=a.obs.copy(),var=a.var.copy()); b.var['source_feature_id']=a.var_names
    b.var_names=mapping.target_id.to_numpy(); b.layers['counts']=x.copy()
    b.uns['biopack']=dict(a.uns['biopack'],feature_namespace=descriptor['target_namespace'],feature_version=descriptor['target_version'])
    b.uns['mapping']={'sha256':descriptor['sha256'],'loss_count':0,'duplicates_policy':'reject','authority':'user_supplied_mapping'}
    path=output/'core.h5ad'; b.write_h5ad(path)
    return {'path':path.name,'format':'h5ad','semantic_type':'mapped_rna_counts','sha256':sha256(path)},[{'operation':'bijective_feature_id_mapping','loss_count':0,'mapping_sha256':descriptor['sha256']}]

def outputs(request,loaded,core,base):
    path=resolve(base,core['path']); require(path.is_relative_to(resolve(base,'.')) and sha256(path)==core['sha256'],'E_OUTPUT','Invalid output path/hash')
    b=ad.read_h5ad(path); a,x=loaded['matrix']
    require(b.obs_names.equals(a.obs_names) and list(b.var_names)==list(loaded['mapping'].target_id),'E_OUTPUT','Mapping changed identities/order')
    require(b.shape==a.shape and 'counts' in b.layers,'E_OUTPUT','Mapping lost counts or axes')
    for y in (b.X,b.layers['counts']):
        delta=sparse.csr_matrix(y)-sparse.csr_matrix(x)
        require(delta.nnz==0,'E_OUTPUT','Mapping changed count values')
    d=request['inputs']['mapping']; require(b.uns['biopack']['feature_namespace']==d['target_namespace'] and b.uns['biopack']['feature_version']==d['target_version'],'E_OUTPUT','Wrong target gene namespace')
    return True
