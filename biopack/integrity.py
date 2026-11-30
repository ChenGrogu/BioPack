from pathlib import Path
import re
from jsonschema import Draft202012Validator
from biopack.common import ROOT,catalog,read_json,plugin,require,tools_registry

def check():
    specs=catalog(); cids=[s['contract_id'] for s in specs]
    require(len(set(cids))==len(cids),'E_CATALOG','Duplicate contracts')
    for path in list((ROOT/'task_specs').rglob('*.schema.json'))+list((ROOT/'data_types').glob('*.schema.json'))+list((ROOT/'extensions').rglob('*.schema.json')):
        schema=read_json(path); Draft202012Validator.check_schema(schema)
        def refs(value):
            if isinstance(value,dict):
                if '$ref' in value: require((path.parent/value['$ref']).resolve().is_file(),'E_CATALOG',f'Broken reference {path}: {value}')
                for v in value.values(): refs(v)
            elif isinstance(value,list):
                for v in value: refs(v)
        refs(schema)
    for s in specs:
        require(re.fullmatch(r'[a-z_][a-z_0-9]*/[a-z_][a-z_0-9]*@\d+\.\d+\.\d+',s['contract_id']),'E_CATALOG','Malformed contract ID')
        for key in ('input_schema','parameter_schema','output_schema','protocol'):
            if isinstance(s[key],dict):Draft202012Validator.check_schema(s[key])
            else:require((ROOT/s[key]).is_file(),'E_CATALOG',f'Missing {key}')
        for name in s['validators'].values():
            if name: require(callable(plugin(name)),'E_CATALOG','Missing validator')
        if s['lifecycle']=='validated':
            require(not s['definition_gaps'] and not s['validation_gaps'] and s['examples'],'E_CATALOG','False validated lifecycle')
        for example in s['examples']:
            require((ROOT/example['path']).is_file(),'E_CATALOG','Missing example')
            if example.get('kind')=='executable_content_example':
                from biopack.catalog_examples import validate_example
                require(validate_example(example,s['contract_id'])['correct'],'E_CATALOG','Example did not produce its declared phase and outcome')
    for t in tools_registry():
        if t.get('bundle'):
            require(Path(t['bundle']).is_file() and read_json(t['bundle'])['contract_id']==t['contract_id'],'E_CATALOG','Unresolvable registered bundle')
            if t['contract_id'] not in cids:
                from biopack.interfaces.registry import validate_config
                config=read_json(t['bundle']).get('interface_configuration',{})
                validate_config(config)
                require(t['contract_id'] in {d['contract_id'] for d in config.get('contracts',[])},'E_CATALOG','Unknown bundle contract')
        else: require(t['contract_id'] in cids and callable(plugin(t['adapter'])),'E_CATALOG','Unresolvable adapter contract')
    tasks={s['task_id']:s['priority'] for s in specs}
    initial_priorities={read_json(p)['task_id']:read_json(p)['priority'] for p in (ROOT/'task_specs').glob('*/*/spec.json')}
    initial=set(initial_priorities)
    require(len(initial)==40,'E_CATALOG','Initial taxonomy must have 40 families')
    return {'status':'passed','task_families':len(initial),'extension_families':len(set(tasks)-initial),'profiles':len(specs),'P0':sum(v=='P0' for v in initial_priorities.values()),'P1':sum(v=='P1' for v in initial_priorities.values()),'validated_profiles':sum(s['lifecycle']=='validated' for s in specs),'input_rule_profiles':sum(bool(s['validators']['input']) for s in specs)}
