"""Trusted content rules for declarative interfaces; no generated validator code."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import anndata as ad
from scipy import sparse
from jsonschema import Draft202012Validator
from biopack.common import contract, require, resolve, sha256
from biopack.validation import matrix, ids

def values(x): return x.data if sparse.issparse(x) else np.asarray(x).ravel()

def axis(expression,request,loaded):
    role,key=expression.split('.')
    if role=='parameter':return [f'dimension_{i+1}' for i in range(request['parameters'][key])]
    a=loaded[role][0]
    return list(a.obs_names if key=='obs' else a.var_names)

def validate_inputs(request,base):
    spec=contract(request['contract_id']); definition=spec['interface_definition']; loaded={}
    for role,d in request['inputs'].items():
        p=resolve(base,d['path'])
        require(p.is_file(),'E_INPUT_MISSING',f'Missing input: {role}')
        require(sha256(p)==d['sha256'],'E_CHECKSUM',f'Input checksum mismatch: {role}')
        if d['format'] in ('csv','tsv'):
            from .file_types import table_input
            loaded[role]=table_input(p,d)
            continue
        if d['format']=='zip':
            from .file_types import model_bundle
            loaded[role]=model_bundle(p,d)
            continue
        loaded[role]=matrix(d,base); a,x=loaded[role]
        for key in ('tissue','coordinate_system','coordinate_unit'):
            if key in d:require(a.uns.get('biopack',{}).get(key)==d[key],'E_SEMANTICS',f'Metadata mismatch: {role}.{key}')
        if d['scale']=='probability':
            require((values(x)<=1).all() and np.allclose(np.asarray(x.sum(axis=1)).ravel(),1,atol=1e-6,rtol=1e-5),'E_PROBABILITY','Probability matrix must sum to one along rows')
    for rule in definition['checks']:
        roles=rule['roles']; keys=rule['keys']; kind=rule['kind']
        if kind=='shared_features':
            shared=set(loaded[roles[0]][0].var_names)
            for role in roles[1:]:shared &= set(loaded[role][0].var_names)
            require(shared,'E_FEATURES','Inputs have no shared features')
        elif kind=='equal_metadata':
            for key in keys:
                require(all(key in request['inputs'][role] for role in roles),'E_SEMANTICS',f'Explicit metadata required: {key}')
                require(len({request['inputs'][role][key] for role in roles})==1,'E_SEMANTICS',f'Input metadata conflict: {key}')
        elif kind=='axis_equal':
            for key in keys:
                expected=axis(roles[0]+'.'+key,request,loaded)
                require(all(axis(role+'.'+key,request,loaded)==expected for role in roles[1:]),'E_ID',f'Input {key} IDs or order differ')
                if key=='obs':
                    require(all('sample_id' in loaded[r][0].obs for r in roles),'E_PAIRING','Explicit sample assignments required for object alignment')
                    require(all(list(loaded[r][0].obs.sample_id)==list(loaded[roles[0]][0].obs.sample_id) for r in roles[1:]),'E_PAIRING','Same IDs have conflicting sample assignments')
        elif kind=='obs_columns':
            for role in roles:
                a=loaded[role][0]
                require(set(keys)<=set(a.obs) and a.obs[keys].notna().all().all(),'E_METADATA',f'Missing observation fields: {role}')
                require(all(a.obs[k].astype(str).str.strip().ne('').all() for k in keys),'E_METADATA','Empty observation fields')
        elif kind=='coordinates':
            for role in roles:
                a=loaded[role][0]
                for key in keys:
                    require(key in a.obsm,'E_COORDINATES',f'Missing coordinates: obsm.{key}')
                    c=np.asarray(a.obsm[key])
                    require(c.shape[0]==a.n_obs and c.ndim==2 and c.shape[1] in (2,3) and np.isfinite(c).all(),'E_COORDINATES','Invalid spatial coordinates')
    return loaded

def validate_output(request,loaded,output,base):
    definition=contract(request['contract_id'])['interface_definition']; rule=definition['output']
    path=resolve(base,output['path'])
    require(path.is_relative_to(Path(base).resolve()) and path.is_file(),'E_OUTPUT','Missing or escaped output file')
    require(sha256(path)==output['sha256'],'E_OUTPUT','Output checksum mismatch')
    if rule['format']=='zip':
        from .file_types import model_bundle
        _, manifest=model_bundle(path)
        require(manifest['features']==axis(rule['var'],request,loaded),'E_OUTPUT','Model feature identity/order mismatch')
        return True
    expected=axis(rule['obs'],request,loaded)
    if rule['format']=='h5ad':
        a=ad.read_h5ad(path); ids(a.obs_names,'output observations'); ids(a.var_names,'output features')
        require(list(a.obs_names)==expected,'E_OUTPUT','Output observation identity/order mismatch')
        require(list(a.var_names)==axis(rule['var'],request,loaded),'E_OUTPUT','Output feature identity/order mismatch')
        require(a.X is not None and np.isfinite(values(a.X)).all(),'E_OUTPUT','Missing/nonfinite matrix values')
        if rule.get('nonnegative'):require((values(a.X)>=0).all(),'E_OUTPUT','Negative output values')
        if rule.get('row_sum_one'):
            require((values(a.X)>=0).all() and (values(a.X)<=1).all() and np.allclose(np.asarray(a.X.sum(axis=1)).ravel(),1,atol=1e-6,rtol=1e-5),'E_OUTPUT','Output probabilities must be in [0,1] and rows sum to one')
        meta=a.uns.get('biopack',{})
        require(meta.get('semantic_type')==rule['semantic_type'] and meta.get('unit')==rule['unit'],'E_OUTPUT','Output semantic type/unit metadata missing or conflicting')
    else:
        df=pd.read_csv(path,sep=',' if rule['format']=='csv' else '\t',dtype=str,keep_default_na=False)
        require(list(df.columns)==list(rule['columns']),'E_OUTPUT','Output fields or order differ from public interface')
        require(list(df[rule['identity_column']])==expected,'E_OUTPUT','Missing/reordered/duplicate output objects')
        schema={'type':'object','properties':rule['columns'],'required':list(rule['columns']),'additionalProperties':False}
        validator=Draft202012Validator(schema)
        for record in df.to_dict('records'):
            for key,field in rule['columns'].items():
                types=field.get('type'); types=types if isinstance(types,list) else [types]
                value=record[key]
                if value=='' and 'null' in types:record[key]=None
                elif 'integer' in types or 'number' in types:
                    try:record[key]=float(value)
                    except ValueError:require(False,'E_OUTPUT',f'Non-numeric output: {key}')
                    require(np.isfinite(record[key]),'E_OUTPUT','Nonfinite numeric output')
                    if 'integer' in types:require(record[key].is_integer(),'E_OUTPUT','Noninteger output'); record[key]=int(record[key])
                elif 'boolean' in types:
                    require(value in ('true','false'),'E_OUTPUT','Boolean TSV must use true/false');record[key]=value=='true'
            errors=list(validator.iter_errors(record));require(not errors,'E_OUTPUT','; '.join(e.message for e in errors[:2]))
    return True
