"""Explicit, lossless matrix preparation and contract-driven method matching.

No learned imputation, implicit log transforms, ID repair or pairing inference.
"""
import csv
import json
import re
import shutil
import uuid
from pathlib import Path
from typing import Literal

import anndata as ad
import h5py
import numpy as np
import pandas as pd
from scipy import sparse
from pydantic import BaseModel,ConfigDict,Field
from biopack.common import ROOT,read_json,write_json,sha256,require,BioPackError,contract
from biopack.interfaces.registry import interface_scope,schema_value
from biopack.validation import ids,validate_inputs,schema_validate
from biopack.web import library


class Dataset(BaseModel):
    model_config=ConfigDict(extra='forbid')
    upload_id: str=Field(pattern=r'^[0-9a-f]{32}$')
    layer: str=Field(default='X',max_length=100)
    axis: Literal['observations_by_features','features_by_observations']='observations_by_features'
    # Existing declarations may be retained. New ones are explicitly user assertions.
    semantics: dict[str,str]=Field(default_factory=dict,max_length=24)
    sample_id: str=Field(default='',max_length=100)
    obs_upload_id: str|None=Field(default=None,pattern=r'^[0-9a-f]{32}$')
    var_upload_id: str|None=Field(default=None,pattern=r'^[0-9a-f]{32}$')


class Preparation(BaseModel):
    model_config=ConfigDict(extra='forbid')
    datasets: list[Dataset]=Field(min_length=1,max_length=8)
    goal: str=Field(default='',max_length=4000)


class MatchRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    prepared_id: str=Field(pattern=r'^[0-9a-f]{32}$')
    entry_id: str=Field(pattern=r'^[0-9a-f]{24}$')
    bindings: dict[str,str]=Field(max_length=30)
    parameters: dict=Field(default_factory=dict)


SEMANTICS={'modality','scale','unit','observation_unit','species','feature_namespace','feature_version','normalization','assembly','region_set_version','coordinates','tissue','coordinate_system','coordinate_unit','provenance_kind','measurement_type','tn5_shift'}


def uploaded(store,key):
    record=store.upload(key);path=(store.root/'uploads'/key/record['name']).resolve()
    require(path.is_relative_to(store.root/'uploads') and path.is_file(),'E_PATH','Upload unavailable')
    require(sha256(path)==record['sha256'],'E_CHECKSUM','Uploaded data changed')
    return path


def _matrix(path,axis='observations_by_features'):
    if path.suffix.lower()=='.h5ad':
        require(axis=='observations_by_features','E_AXIS','h5ad axes are obs × var; do not transpose based on a guess')
        # Refuse decompression explosions before reading a local upload into memory.
        with h5py.File(path,'r') as h:
            sizes=[]
            h.visititems(lambda _,v:sizes.append(v.size*v.dtype.itemsize) if isinstance(v,h5py.Dataset) else None)
            require(sum(sizes)<=1024**3,'E_RESOURCE','This interactive converter allows up to 1 GiB decoded arrays; use an offline conversion for larger files')
        return ad.read_h5ad(path)
    require(path.suffix.lower() in ('.csv','.tsv'),'E_FORMAT','Supported conversion: h5ad or ID-labelled CSV/TSV matrix')
    require(path.stat().st_size<=64*1024**2,'E_RESOURCE','Interactive CSV/TSV conversion limit is 64 MiB; use sparse h5ad for larger matrices')
    sep='\t' if path.suffix.lower()=='.tsv' else ','
    with path.open(encoding='utf-8-sig',newline='') as stream:header=next(csv.reader(stream,delimiter=sep))
    ids(header[1:],'column IDs')
    df=pd.read_csv(path,sep=sep,keep_default_na=False,dtype=str)
    df=df.set_index(df.columns[0])
    ids(df.index,'row IDs');ids(df.columns,'column IDs')
    df=df.apply(pd.to_numeric,errors='raise')
    if axis=='features_by_observations':df=df.T
    return ad.AnnData(sparse.csr_matrix(df.to_numpy(dtype=np.float64)),obs=pd.DataFrame(index=df.index.astype(str)),var=pd.DataFrame(index=df.columns.astype(str)))


def _selected(a,layer):
    require(layer=='X' or layer in a.layers,'E_LAYER','Selected layer is absent')
    x=a.X if layer=='X' else a.layers[layer]
    require(x is not None,'E_LAYER','Selected matrix is absent')
    values=x.data if sparse.issparse(x) else np.asarray(x).ravel()
    require(np.isfinite(values).all(),'E_VALUES','Non-finite matrix values')
    return x,values


def inspect(store,key):
    path=uploaded(store,key)
    if path.suffix.lower() not in ('.h5ad','.csv','.tsv'):
        return {'name':path.name,'format':path.suffix,'supported':False,'reason':'当前转换器接受 h5ad 或带唯一行列 ID 的 CSV/TSV；其他格式保留原文件，未做转换。'}
    a=_matrix(path);ids(a.obs_names,'observation IDs');ids(a.var_names,'feature IDs')
    layers=[]
    available=(['X'] if a.X is not None else [])+list(a.layers.keys())
    require(available,'E_LAYER','No matrix found in X or layers')
    for layer in available:
        x,values=_selected(a,layer)
        layers.append({'name':layer,'sparse':sparse.issparse(x),'nonnegative':bool((values>=0).all()),'integer_values':bool(np.equal(values,np.floor(values)).all())})
    return {'name':path.name,'supported':True,'shape':list(a.shape),'format':path.suffix[1:],'layers':layers,'obs_columns':list(a.obs.columns),'var_columns':list(a.var.columns),'obsm':list(a.obsm.keys()),'semantics':{k:str(v) for k,v in a.uns.get('biopack',{}).items() if k in SEMANTICS},'notice':'整数和 h5ad 扩展名均不能证明是原始 counts；请保留已有声明或按数据来源补充。'}


def _metadata(a,frame,path):
    sep='\t' if path.suffix.lower()=='.tsv' else ','
    with path.open(encoding='utf-8-sig',newline='') as stream:header=next(csv.reader(stream,delimiter=sep))
    ids(header[1:],'metadata column IDs')
    df=pd.read_csv(path,sep=sep,keep_default_na=False,dtype=str)
    df=df.set_index(df.columns[0])
    df.index=df.index.astype(str);ids(df.index,frame+' metadata IDs')
    target=getattr(a,frame)
    require(set(df.index)==set(target.index),'E_ID','Metadata IDs must exactly match matrix IDs')
    for key in df.columns:
        aligned=df.loc[target.index,key]
        if key in target:require(target[key].astype(str).equals(aligned.astype(str)),'E_SEMANTICS','Conflicting metadata column '+key)
        else:target[key]=aligned


def prepare(store,payload):
    key=uuid.uuid4().hex;folder=store.root/'prepared'/key;folder.mkdir(parents=True)
    report={'version':'1.0.0','prepared_id':key,'goal':payload.goal,'status':'preparing','datasets':[],'operations':[]}
    write_json(folder/'conversion.json',report)
    try:
        for i,item in enumerate(payload.datasets):
            path=uploaded(store,item.upload_id);a=_matrix(path,item.axis);ids(a.obs_names,'observation IDs');ids(a.var_names,'feature IDs')
            for frame,upload_id in [('obs',item.obs_upload_id),('var',item.var_upload_id)]:
                if upload_id:_metadata(a,frame,uploaded(store,upload_id))
            if item.sample_id:
                if 'sample_id' in a.obs:require(a.obs.sample_id.eq(item.sample_id).all(),'E_SEMANTICS','Existing sample IDs conflict; do not collapse samples')
                else:a.obs['sample_id']=item.sample_id
            require('sample_id' in a.obs and a.obs.sample_id.notna().all() and a.obs.sample_id.astype(str).str.strip().ne('').all(),'E_ID','Supply actual sample_id or an ID-matched observation metadata table')
            declared=a.uns.get('biopack',{}) if item.layer=='X' else a.uns.get('biopack_layers',{}).get(item.layer,{})
            existing={k:str(v) for k,v in declared.items() if k in SEMANTICS}
            require(set(item.semantics)<=SEMANTICS,'E_SEMANTICS','Unknown semantic declaration')
            for field,value in item.semantics.items():
                require(value.strip() and len(value)<200,'E_SEMANTICS','Empty or oversized declaration')
                if field in existing:require(existing[field]==value,'E_SEMANTICS','Cannot relabel existing '+field)
            semantic={**existing,**item.semantics}
            for field in ('modality','scale','observation_unit','unit','species','feature_namespace','feature_version','normalization'):
                require(bool(semantic.get(field)),'E_SEMANTICS','Declare '+field+' from the data source')
            x,values=_selected(a,item.layer)
            if semantic['scale'] not in ('residuals','embedding'):require((values>=0).all(),'E_SCALE','Negative values for a nonnegative representation')
            if semantic['scale']=='raw_counts':
                require(np.equal(values,np.floor(values)).all(),'E_SCALE','Counts must contain integer values')
                require(semantic['normalization']=='none','E_SCALE','Raw counts cannot carry a normalization transform')
            if item.layer!='X':a.X=x.copy()
            if item.obs_upload_id and {'spatial_x','spatial_y'}<=set(a.obs) and 'spatial' not in a.obsm:
                a.obsm['spatial']=a.obs[['spatial_x','spatial_y']].to_numpy(dtype=float)
                require(np.isfinite(a.obsm['spatial']).all(),'E_VALUES','Invalid explicit spatial coordinates')
            a.uns['biopack']=semantic
            a.uns['biopack_preparation']={'source_sha256':sha256(path),'selected_layer':item.layer,'axis':item.axis,'declarations':'user supplied or preserved; biological meaning not independently proven'}
            filename=f'dataset_{i+1}.h5ad';target=folder/filename;a.write_h5ad(target,compression='gzip')
            descriptor={**semantic,'format':'h5ad','axis':'observations_by_features','layer':'X','path':filename,'sha256':sha256(target)}
            report['datasets'].append({'id':f'dataset_{i+1}','name':path.name,'descriptor':descriptor,'shape':list(a.shape),'sparse':sparse.issparse(a.X)})
            report['operations'].append({'dataset':f'dataset_{i+1}','input_sha256':sha256(path),'output_sha256':sha256(target),'selected_layer':item.layer,'axis':item.axis,'obs_metadata_sha256':sha256(uploaded(store,item.obs_upload_id)) if item.obs_upload_id else None,'var_metadata_sha256':sha256(uploaded(store,item.var_upload_id)) if item.var_upload_id else None,'added_declarations':{k:v for k,v in item.semantics.items() if k not in existing},'normalization_applied':False,'id_repair':False,'input_overwritten':False})
        report['status']='passed';write_json(folder/'conversion.json',report)
        return {**report,'matches':match(store,report)}
    except Exception as exc:
        report.update(status='failed',error={'code':getattr(exc,'code','E_CONVERSION'),'message':str(exc)});write_json(folder/'conversion.json',report);raise


def recommendations(store,report):
    """Recommendations use declarations; full method prerequisites still apply."""
    from biopack.advisor.schemas import Profile
    from biopack.advisor.engine import infer_local,recommend
    from biopack.web.method_library import inventory
    profile=infer_local(report.get('goal',''),Profile().model_dump());domains=[];scales=set()
    for item in report['datasets']:
        d=item['descriptor'];mod=d.get('modality','');unit=d.get('observation_unit','');scales.add(d.get('scale'))
        if unit=='spatial_location':domain='spatial'
        elif mod=='rna':domain='bulk_rna' if unit in ('sample','biological_sample') else 'scrna'
        elif mod=='atac':domain='bulk_atac' if unit in ('sample','biological_sample') else 'scatac'
        else:continue
        domains.append(domain)
    if {'scrna','scatac'}<=set(domains):domains.append('rna_atac')
    profile['domains']=list(dict.fromkeys(domains));profile['formats']=['h5ad']
    allowed=Profile.model_fields['representation'].annotation.__args__
    if len(scales)==1 and next(iter(scales)) in allowed:profile['representation']=next(iter(scales))
    return recommend(profile,report.get('goal',''),inventory(store),index_root=store.root/'knowledge')


def expanded_schema(value):
    origin=ROOT if isinstance(value,dict) else (ROOT/value).parent
    value=schema_value(value)
    def expand(node,base):
        if isinstance(node,dict):
            if '$ref' in node:
                p=(base/node['$ref']).resolve();require(p.is_relative_to(ROOT),'E_SCHEMA','Nonlocal schema reference');return expand(read_json(p),p.parent)
            return {k:expand(v,base) for k,v in node.items()}
        if isinstance(node,list):return [expand(x,base) for x in node]
        return node
    return expand(value,origin)


def descriptor_for(dataset,schema):
    data=dataset['descriptor'];props=schema.get('properties',{});value={}
    require(props.get('format',{}).get('const')=='h5ad','E_FORMAT','Matrix conversion cannot substitute for a table, graph, fragments or reference asset')
    for key,rule in props.items():
        if key=='semantic_type' and 'const' in rule:value[key]=rule['const']
        elif key in data:value[key]=data[key]
    # Role names such as reference_counts may share raw RNA semantics, but modality,
    # scale, observation unit and all required declarations must independently match.
    schema_validate(value,schema)
    return value


def parameters_template(schema):
    result={}
    for key,p in schema.get('properties',{}).items():
        if 'const' in p:result[key]=p['const']
        elif 'default' in p:result[key]=p['default']
        elif key in schema.get('required',[]):result[key]=None
    return result


def match(store,report):
    matches=[]
    for entry in library.inventory(store):
        bundle=read_json(entry['_bundle_path'])
        with interface_scope(bundle.get('interface_configuration',{'version':'1.0.0','mode':'defaults','contracts':[]})):
            spec=contract(entry['contract_id']);schema=expanded_schema(spec['input_schema']);params=expanded_schema(spec['parameter_schema'])
            roles=[]
            for role,rule in schema.get('properties',{}).items():
                candidates=[];rejected=[]
                for dataset in report['datasets']:
                    try:descriptor_for(dataset,rule);candidates.append(dataset['id'])
                    except BioPackError as exc:rejected.append({'dataset':dataset['id'],'reason':str(exc)})
                roles.append({'role':role,'required':role in schema.get('required',[]),'candidates':candidates,'rejected':rejected})
            relevant=any(r['candidates'] for r in roles)
            if not relevant:continue
            missing=[r['role'] for r in roles if r['required'] and not r['candidates']]
            matches.append({'entry_id':entry['entry_id'],'tool_id':entry['tool_id'],'name':entry['default_title'],'task_name':entry['task_name'],'contract_id':entry['contract_id'],'status':'missing_inputs' if missing else 'needs_validation','roles':roles,'missing_inputs':missing,'parameters':parameters_template(params),'parameter_schema':params,'notice':'初步匹配；完整请求的跨输入语义和实际内容仍须校验。'})
    return sorted(matches,key=lambda m:(bool(m['missing_inputs']),m['name']))


def create_request(store,payload):
    folder=store.root/'prepared'/payload.prepared_id;report=read_json(folder/'conversion.json')
    require(report['status']=='passed','E_CONVERSION','Preparation did not pass')
    entry=library.select(store,entry=payload.entry_id);require(entry is not None,'E_TOOL','Select an installed capability')
    bundle=read_json(entry['_bundle_path']);datasets={d['id']:d for d in report['datasets']}
    with interface_scope(bundle.get('interface_configuration',{'version':'1.0.0','mode':'defaults','contracts':[]})):
        spec=contract(entry['contract_id']);schema=expanded_schema(spec['input_schema']);inputs={}
        for role,key in payload.bindings.items():
            require(role in schema['properties'] and key in datasets,'E_INPUT','Unknown role or dataset binding')
            inputs[role]=descriptor_for(datasets[key],schema['properties'][role])
        request={'protocol_version':'1.0.0','contract_id':entry['contract_id'],'inputs':inputs,'parameters':payload.parameters,'execution':{'seed':1,'cpus':1,'memory_mb':2048,'timeout_seconds':1800,'network':False}}
        validate_inputs(request,folder)
    # Immutable per-request record; a second selection never overwrites the first.
    request_path=folder/('request_'+uuid.uuid4().hex[:12]+'.json');write_json(request_path,request)
    result={'prepared_id':payload.prepared_id,'entry_id':entry['entry_id'],'request':request,'request_id':None,'data_ids':[],'status':'passed'}
    for path in [request_path,*dict.fromkeys(folder/d['path'] for d in inputs.values())]:
        key=uuid.uuid4().hex;target=store.root/'uploads'/key/path.name;target.parent.mkdir(parents=True);shutil.copyfile(path,target)
        record={'id':key,'name':path.name,'sha256':sha256(target),'size':target.stat().st_size};store.add_upload(record)
        if path==request_path:result['request_id']=key
        else:result['data_ids'].append(key)
    write_json(folder/('selection_'+request_path.stem+'.json'),{**result,'bundle_sha256':sha256(entry['_bundle_path'])})
    return result
