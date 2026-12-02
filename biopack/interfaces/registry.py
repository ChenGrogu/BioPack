"""Compile data-only interface definitions into executable contract descriptors."""
import copy
import hashlib
import json
import os
import re
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path
import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from biopack.common import ROOT, BioPackError, require, read_json

DOMAINS = {'scrna','scatac','bulk_rna','bulk_atac','rna_atac','spatial'}
_active = ContextVar('biopack_interfaces', default=None)
NAME = r'^[a-z][a-z0-9_]{0,79}$'
CID = r'^[a-z][a-z0-9_]*/[a-z][a-z0-9_]*@\d+\.\d+\.\d+$'

def object_schema(properties, required=None):
    return {'type':'object','properties':properties,'required':list(properties) if required is None else required,'additionalProperties':False}

def string(): return {'type':'string','minLength':1}

@lru_cache(maxsize=1)
def default_pack():
    return yaml.safe_load((ROOT/'interfaces/defaults.yaml').read_text(encoding='utf-8'))

def schema_value(value):
    return copy.deepcopy(value) if isinstance(value,dict) else read_json(ROOT/value)

def checked_schema(schema):
    require(isinstance(schema,dict),'E_INTERFACE','Schema must be an object')
    require(len(json.dumps(schema))<40000,'E_INTERFACE','Schema too large')
    def visit(v,depth=0):
        require(depth<20,'E_INTERFACE','Schema nesting too deep')
        if isinstance(v,dict):
            require(not {'$ref','$dynamicRef','$id','pattern','patternProperties'}&set(v),'E_INTERFACE','Custom schemas cannot fetch references or execute regex patterns')
            for x in v.values(): visit(x,depth+1)
        elif isinstance(v,list):
            for x in v: visit(x,depth+1)
    visit(schema)
    try: Draft202012Validator.check_schema(schema)
    except SchemaError as exc: raise BioPackError('E_INTERFACE', 'Invalid custom JSON Schema: '+exc.message) from exc
    require(schema.get('type')=='object' and schema.get('additionalProperties') is False,'E_INTERFACE','Closed object schema required')
    return schema

def data_schema(name):
    require(re.fullmatch(NAME,name),'E_INTERFACE','Invalid data type')
    from .file_types import schemas
    if name in schemas(): return copy.deepcopy(schemas()[name])
    p=ROOT/'data_types'/(name+'.schema.json')
    if p.is_file(): return read_json(p)
    types=default_pack()['data_types']
    require(name in types,'E_INTERFACE',f'Unknown semantic data type: {name}')
    data=types[name]
    require(data.get('executable',False),'E_INTERFACE',f'Data type is surveyed but has no content reader: {name}')
    base=read_json(ROOT/'data_types/rna_count_matrix.schema.json')
    for k,v in data['constants'].items(): base['properties'][k]={'const':v}
    for k in data.get('metadata',[]): base['properties'][k]=string()
    base['required']=list(base['properties'])
    return base

def supported_data_types():
    names=[p.name.removesuffix('.schema.json') for p in (ROOT/'data_types').glob('*.schema.json') if read_json(p).get('properties',{}).get('format',{}).get('const')=='h5ad']
    names += [name for name,item in default_pack()['data_types'].items() if item.get('executable')]
    from .file_types import schemas
    return {**{name:data_schema(name) for name in names}, **schemas()}

def definition_schema():
    inp=object_schema({'role':{'type':'string','pattern':NAME},'type':{'type':'string','pattern':NAME}})
    check={'type':'object','properties':{'kind':{'enum':['shared_features','equal_metadata','obs_columns','coordinates','axis_equal']},'roles':{'type':'array','items':string(),'minItems':1},'keys':{'type':'array','items':string()}},'required':['kind','roles','keys'],'additionalProperties':False}
    output={'type':'object','properties':{'format':{'enum':['h5ad','tsv','csv','zip']},'semantic_type':string(),'filename':string(),'obs':string(),'var':string(),'nonnegative':{'type':'boolean'},'row_sum_one':{'type':'boolean'},'columns':{'type':'object'},'identity_column':string(),'unit':string()},'required':['format','semantic_type','filename','unit'],'additionalProperties':False}
    return object_schema({'contract_id':{'type':'string','pattern':CID},'name':string(),'domains':{'type':'array','items':{'enum':sorted(DOMAINS)},'minItems':1,'uniqueItems':True},'goal':string(),'inputs':{'type':'array','items':inp,'minItems':1,'maxItems':8},'parameters':{'type':'object'},'output':output,'checks':{'type':'array','items':check,'maxItems':30},'basis':{'type':'array','items':string(),'minItems':1},'limitations':{'type':'array','items':string()}})

def compile_definition(definition):
    d=copy.deepcopy(definition)
    errors=list(Draft202012Validator(definition_schema()).iter_errors(d))
    require(not errors,'E_INTERFACE','; '.join(e.message for e in errors[:3]))
    roles=[x['role'] for x in d['inputs']]
    require(len(set(roles))==len(roles),'E_INTERFACE','Duplicate input roles')
    ins={x['role']:data_schema(x['type']) for x in d['inputs']}
    from .file_types import schemas as file_schemas
    require(all(ins[x['role']]['properties'].get('format',{}).get('const')=='h5ad' or x['type'] in file_schemas() for x in d['inputs']),'E_INTERFACE','Input type requires a registered content reader')
    params=checked_schema(d['parameters']); out=d['output']
    require(re.fullmatch(r'[a-zA-Z0-9_-]+\.(h5ad|tsv|csv|zip)',out['filename']) and out['filename'].endswith('.'+out['format']),'E_INTERFACE','Output filename must be a simple matching basename')
    require(out['format']=='zip' or 'obs' in out,'E_INTERFACE','Output observation identity is required')
    for axis in (out.get('obs'),out.get('var')):
        if axis is None: continue
        pieces=axis.split('.')
        require(len(pieces)==2,'E_INTERFACE','Output axis must refer to input role.obs/var or parameter.<integer>')
        if pieces[0]=='parameter':
            require(pieces[1] in params.get('properties',{}) and params['properties'][pieces[1]].get('type')=='integer' and params['properties'][pieces[1]].get('minimum',0)>0,'E_INTERFACE','Dimension parameter must be a positive integer')
        else: require(pieces[0] in roles and pieces[1] in ('obs','var'),'E_INTERFACE','Unknown output identity axis')
    if out['format']=='h5ad': require('var' in out,'E_INTERFACE','Both matrix axes must be defined')
    elif out['format']=='zip':
        require(out['semantic_type']=='model_bundle' and out['unit']=='model_artifact' and 'var' in out and not {'obs','columns','identity_column','nonnegative','row_sum_one'} & set(out),'E_INTERFACE','Model output requires ordered feature axis, model_bundle semantics and model_artifact unit')
    else:
        require(out.get('columns') and out.get('identity_column') in out['columns'],'E_INTERFACE','Typed TSV fields and an identity column required')
        checked_schema(object_schema(out['columns']))
        require(all(v.get('type') in ('string','number','integer','boolean') or v.get('type') in (['number','null'],['string','null']) for v in out['columns'].values()),'E_INTERFACE','TSV fields must be scalar')
    for c in d['checks']:
        require(set(c['roles'])<=set(roles),'E_INTERFACE','Check references an unknown role')
        require(len(c['roles'])>=2 if c['kind'] in ('shared_features','equal_metadata','axis_equal') else True,'E_INTERFACE','Cross-input check needs two roles')
        require(c['keys'] or c['kind']=='shared_features','E_INTERFACE','Check needs explicit keys')
        if c['kind']=='axis_equal': require(set(c['keys'])<={'obs','var'},'E_INTERFACE','Invalid identity axis')
    task,tail=d['contract_id'].split('/'); profile,version=tail.split('@')
    digest=hashlib.sha256(json.dumps(d,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    descriptor=object_schema({'path':{'const':out['filename']},'format':{'const':out['format']},'semantic_type':{'const':out['semantic_type']},'sha256':{'type':'string','pattern':'^[a-f0-9]{64}$'}})
    return {'task_id':task,'profile_id':profile,'schema_version':version,'contract_id':d['contract_id'],'name':{'zh':d['name'],'en':task.replace('_',' ')},'aliases':[],'domains':d['domains'],'priority':'extension','lifecycle':'draft','goal':d['goal'],'scope':d['goal'],'excludes':'No undeclared input scale, identity, statistical target or output conversion','input_schema':object_schema(ins),'parameter_schema':params,'output_schema':descriptor,'protocol':'task_specs/protocol.schema.json','inputs':[{'role':x['role'],'type':x['type'],'required':True,'cardinality':1} for x in d['inputs']],'outputs':{'core':{**out,'fields':list(out.get('columns',{}))}},'validators':{'input':'biopack.interfaces.validation:validate_inputs','output':'biopack.interfaces.validation:validate_output'},'examples':[],'definition_gaps':[],'validation_gaps':['Declarative content checks do not establish original-method fidelity or full scientific acceptance'], 'basis':d['basis'],'semantic_constraints':d['checks'],'assets':{'policy':'Algorithm assets are versioned by capability, never undeclared required request fields'},'allowed_conversions':['Declared, identity-preserving conversion only'],'forbidden_conversions':['Implicit normalization','Inferred measured pairing','Predicted values relabelled as observations'],'interface_definition':d,'interface_sha256':digest,'edam':{'id':None,'reason':'No exact mapping independently verified'},'compatibility':'Exact contract_id and interface_sha256; user interfaces do not overwrite defaults'}

def validate_config(config):
    require(len(json.dumps(config))<=160000,'E_INTERFACE','Interface configuration exceeds size budget')
    require(isinstance(config,dict) and set(config)<= {'version','mode','description','contracts','preferred_contracts'},'E_INTERFACE','Unknown interface configuration fields')
    require(config.get('version')=='1.0.0' and config.get('mode','auto') in ('auto','defaults','custom'),'E_INTERFACE','Invalid interface version/mode')
    require(isinstance(config.get('description',''),str) and len(config.get('description',''))<=12000,'E_INTERFACE','Interface description too long')
    definitions=config.get('contracts',[])
    require(isinstance(definitions,list) and len(definitions)<=20,'E_INTERFACE','At most 20 custom interfaces')
    specs=[compile_definition(d) for d in definitions]
    ids=[s['contract_id'] for s in specs]
    require(len(ids)==len(set(ids)),'E_INTERFACE','Duplicate custom contract ID')
    # Never override a frozen built-in or default ID, even if it looks similar.
    base={read_json(p)['contract_id'] for p in (ROOT/'task_specs').glob('*/*/spec.json')}
    base|={d['contract_id'] for d in default_pack()['executable_definitions']}
    base|={d['contract_id'] for d in default_pack()['survey_profiles']}
    for p in read_json(ROOT/'taxonomy/extensions.json').get('specs',[]): base.add(read_json(ROOT/p)['contract_id'])
    require(not base.intersection(ids),'E_INTERFACE','Custom contracts require a new ID; existing contracts cannot be overwritten')
    preferred=config.get('preferred_contracts',[])
    require(isinstance(preferred,list) and all(isinstance(x,str) and x in base|set(ids) for x in preferred),'E_INTERFACE','Unknown preferred contract')
    return copy.deepcopy(config)

def active_config():
    value=_active.get()
    if value is not None:return value
    path=os.environ.get('BIOPACK_INTERFACES_FILE')
    return validate_config(read_json(path)) if path else {'version':'1.0.0','mode':'auto','contracts':[]}

@contextmanager
def interface_scope(config):
    token=_active.set(validate_config(config))
    try:yield
    finally:_active.reset(token)

def extra_specs():
    specs=[compile_definition(d) for d in default_pack()['executable_definitions']+active_config().get('contracts',[])]
    for row in default_pack()['survey_profiles']:
        ins={x['role']:object_schema({'path':string(),'sha256':{'type':'string','pattern':'^[a-f0-9]{64}$'},'format':{'const':x['format']},'semantic_type':{'const':x['type']}}) for x in row['inputs']}
        specs.append({'task_id':row['task_id'],'profile_id':row['profile_id'],'schema_version':'1.0.0','contract_id':row['contract_id'],'name':{'zh':row['name'],'en':row['task_id'].replace('_',' ')},'aliases':[],'domains':row['domains'],'priority':'extension','lifecycle':'draft','goal':row['core_output'],'scope':row['profile_boundary'],'inputs':row['inputs'],'outputs':{'core':{'semantic_type':row['task_id'],'format':row['output_format'],'meaning':row['core_output']}},'input_schema':object_schema(ins),'parameter_schema':row['parameter_schema'],'output_schema':object_schema({'path':string(),'sha256':{'type':'string','pattern':'^[a-f0-9]{64}$'},'format':{'const':row['output_format']},'semantic_type':{'const':row['task_id']}}),'protocol':'task_specs/protocol.schema.json','validators':{'input':None,'output':None},'examples':[],'definition_gaps':row['gaps'],'validation_gaps':row['gaps'],'basis':row['basis'],'survey_only':True})
    return specs
