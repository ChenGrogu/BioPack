"""Portable interface definitions for documentation and preparation checks."""
import copy
from biopack.common import ROOT, contract, read_json, require


def expanded_schema(value,root=ROOT):
    root=root.resolve()
    origin=root if isinstance(value,dict) else (root/value).parent
    def expand(node,base,seen=()):
        if isinstance(node,dict):
            if '$ref' in node:
                path=(base/node['$ref']).resolve()
                require(path.is_relative_to(root) and path not in seen,'E_SCHEMA','Nonlocal or circular schema reference')
                return expand(read_json(path),path.parent,(*seen,path))
            return {k:expand(v,base,seen) for k,v in node.items()}
        if isinstance(node,list):return [expand(v,base,seen) for v in node]
        return node
    if not isinstance(value,dict):
        path=(root/value).resolve()
        require(path.is_relative_to(root) and path.is_file(),'E_BENCHMARK_INTERFACE','Frozen schema is missing from this delivery')
        value=read_json(path)
    return expand(value,origin)


def snapshot(contract_id):
    return definition_snapshot(contract(contract_id))


def definition_snapshot(value,root=ROOT):
    spec=copy.deepcopy(value)
    for name in ['input_schema','parameter_schema','output_schema']:spec[name]=expanded_schema(spec[name],root)
    # Examples point into an installation, not the public interface definition.
    spec.pop('examples',None)
    return spec


def delivered_snapshot(bundle_path):
    """Read the delivered definition; never resolve its schemas using today's catalogue."""
    root=bundle_path.parent
    expanded=root/'input-output-specification.json'
    original=root/'interface.json'
    require(expanded.is_file() or original.is_file(),'E_BENCHMARK_INTERFACE','Delivery lacks a frozen input/output definition')
    if expanded.is_file():return definition_snapshot(read_json(expanded),root)
    return definition_snapshot(read_json(original),root/'specification')


def check_validation_compatibility(frozen,current):
    """Allow recorded documentation updates, never changed schemas or scientific rules."""
    fields=('contract_id','task_id','profile_id','schema_version','goal','scope','excludes',
            'inputs','input_schema','parameter_schema','output_schema','validators','protocol',
            'semantic_constraints','assets','allowed_conversions','forbidden_conversions',
            'interface_definition','interface_sha256')
    require(all(frozen.get(k)==current.get(k) for k in fields),'E_BENCHMARK_INTERFACE',
            'Frozen schemas or scientific rules differ from the active validator definition')
    before=copy.deepcopy(frozen.get('outputs',{}));after=copy.deepcopy(current.get('outputs',{}))
    # The 2026-11-29 documentation update added field descriptions to existing
    # schemas without altering their types/ranges or executable criteria. Only
    # that additive annotation is allowed; all frozen output meanings stay exact.
    if 'field_types' not in before.get('core',{}):after.get('core',{}).pop('field_types',None)
    require(before==after,'E_BENCHMARK_INTERFACE','Frozen output meaning differs from the active definition')
