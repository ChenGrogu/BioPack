"""Deterministic small synthetic input generation, independent of adapter/model output."""
import copy
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import sparse
import anndata as ad
from biopack.common import write_json, sha256, require, BioPackError

def create_requests(spec,folder):
    require(all(s['properties']['format'].get('const')=='h5ad' for s in spec['input_schema']['properties'].values()),'E_VALIDATION_DATA','This interface needs explicit validation requests and data; no model weights or real table semantics are fabricated')
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True);d=spec['interface_definition'];requests=[]
    for case in (1,2):
        rng=np.random.default_rng(8730+case);loaded={};descriptors={}
        for i,entry in enumerate(d['inputs']):
            role=entry['role'];schema=spec['input_schema']['properties'][role]
            descriptor={k:v['const'] for k,v in schema['properties'].items() if 'const' in v}
            descriptor.update(layer='X',species='Homo sapiens',feature_namespace='gene_symbol',feature_version='synthetic-v1',normalization='none',sample_id='synthetic_sample')
            descriptor.pop('sample_id')
            for key in schema['required']:
                if key not in descriptor and key not in ('path','sha256'):descriptor[key]={'tissue':'synthetic_tissue','coordinate_system':'synthetic_slide','coordinate_unit':'micrometer','assembly':'synthetic','region_set_version':'v1','coordinates':'zero_based_half_open'}.get(key,'synthetic')
            n=7+case+i;g=12+case
            obs=[f'{role}_{j}' for j in range(n)];var=[f'GENE{j}' for j in range(g)]
            if descriptor['scale']=='probability':var=[f'spot_{j}' for j in range(4+case)];g=len(var)
            a=ad.AnnData(sparse.csr_matrix(rng.poisson(3,(n,g)).astype(float)),obs=pd.DataFrame({'sample_id':['sample1']*n,'label':['type_'+str(j%2) for j in range(n)]},index=obs),var=pd.DataFrame(index=var))
            a.obsm['spatial']=rng.uniform(0,100,(n,2));a.uns['biopack']={k:v for k,v in descriptor.items() if k not in ('layer','axis','format')}
            if descriptor['scale']=='probability':
                x=rng.uniform(.1,1,(n,g));a.X=sparse.csr_matrix(x/x.sum(axis=1,keepdims=True))
                descriptor['feature_namespace']='spatial_location_id';a.uns['biopack']['feature_namespace']=descriptor['feature_namespace']
            if descriptor['scale']=='log1p':a.X.data=np.log1p(a.X.data)
            if descriptor['modality']=='atac':
                a.var['chrom']='chr1';a.var['start']=np.arange(g)*100;a.var['end']=a.var.start+50
            loaded[role]=a;descriptors[role]=descriptor
        for check in d['checks']:
            if check['kind']=='axis_equal':
                origin=loaded[check['roles'][0]]
                for role in check['roles'][1:]:
                    a=loaded[role]
                    for key in check['keys']:
                        require((a.n_obs if key=='obs' else a.n_vars)>=(origin.n_obs if key=='obs' else origin.n_vars),'E_VALIDATION_DATA','Synthetic fixture cannot reconcile axis dimensions; supply real standard requests')
                        if key=='obs':a=a[:origin.n_obs].copy();a.obs_names=origin.obs_names.copy();a.obs['sample_id']=list(origin.obs.sample_id)
                        else:a=a[:,:origin.n_vars].copy();a.var_names=origin.var_names.copy()
                    if descriptors[role]['scale']=='probability':a.X=sparse.diags(1/np.asarray(a.X.sum(axis=1)).ravel())@a.X
                    loaded[role]=a
        for role,a in loaded.items():
            path=folder/f'case{case}_{role}.h5ad';a.write_h5ad(path);descriptors[role].update(path=path.name,sha256=sha256(path))
        parameters={}
        for name,p in spec['parameter_schema']['properties'].items():
            if name not in spec['parameter_schema']['required']:continue
            if 'const' in p:value=p['const']
            elif 'default' in p:value=p['default']
            elif 'enum' in p:value=p['enum'][0]
            elif p.get('type')=='integer':value=max(p.get('minimum',1),min(10,p.get('maximum',10)))
            elif p.get('type')=='number':value=p.get('minimum',.1)
            else:raise BioPackError('E_VALIDATION_DATA',f'Provide a meaningful validation value for parameter {name}')
            parameters[name]=value
        request={'protocol_version':'1.0.0','contract_id':spec['contract_id'],'inputs':descriptors,'parameters':parameters,'execution':{'seed':case,'cpus':1,'memory_mb':2048,'timeout_seconds':180,'network':False}}
        path=folder/f'case{case}.json';write_json(path,request)
        from biopack.validation import validate_inputs
        validate_inputs(request,folder);requests.append(path)
    bad=copy.deepcopy(request);next(iter(bad['inputs'].values()))['sha256']='0'*64
    write_json(folder/'checksum.invalid.json',bad)
    try:validate_inputs(bad,folder)
    except BioPackError as exc:require(exc.code=='E_CHECKSUM','E_VALIDATION_DATA','Unexpected negative fixture result')
    else:raise BioPackError('E_VALIDATION_DATA','Negative fixture accepted')
    write_json(folder/'fixture-provenance.json',{'data_kind':'synthetic','seed':[8731,8732],'case_count':2,'positive_inputs':'passed','negative_checksum':'rejected','scientific_fidelity':'not_run','real_data_analysis':'not_run','selection':'Independent deterministic generator; no model/adapter values used'})
    return requests
