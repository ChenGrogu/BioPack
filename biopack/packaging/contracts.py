"""Compile evidence-backed interface mappings and enforce frozen preconditions.

Literal grounding verifies where a claim came from, not whether the model's
interpretation is scientifically true. Runtime and independent fidelity gates
remain separate from the mapping assessment.
"""
import copy
from pathlib import Path

from biopack.common import ROOT, BioPackError, contract, read_json, require, resolve, sha256, write_json
from biopack.packaging.evidence import capture, digest
from biopack.packaging.schemas import EVIDENCE, S, array, obj

SEMANTIC_FIELDS = ('modality', 'scale', 'observation_unit', 'unit', 'normalization', 'pairing', 'coordinates')
OPERATIONS = ['identity', 'select_declared_layer', 'reorder_by_id', 'transpose', 'sparse_to_dense', 'original_method_preprocessing']
CLAIM = obj({'field': {'enum': list(SEMANTIC_FIELDS)}, 'accepted_values': array(S), 'evidence': array(EVIDENCE)})
TRANSFORMATION = obj({'operation': {'enum': OPERATIONS}, 'reason': S, 'evidence': array(EVIDENCE)})
MAPPING = obj({
    'inputs': array(obj({'role': S, 'method_argument': S, 'semantics': array(CLAIM), 'transformations': array(TRANSFORMATION)})),
    'parameters': array(obj({'parameter': S, 'method_argument': S, 'evidence': array(EVIDENCE)})),
    'outputs': array(obj({'field': S, 'method_result': S, 'evidence': array(EVIDENCE)})),
    'limitations': array(S),
})


def resolved_schema(value, base=ROOT, seen=(), reference=True):
    if isinstance(value, str) and reference:
        path = resolve(base, value)
        require(path.is_relative_to(ROOT), 'E_SCHEMA', 'Contract reference outside installation')
        require(str(path) not in seen, 'E_SCHEMA', 'Cyclic contract reference')
        return resolved_schema(read_json(path), path.parent, seen + (str(path),))
    if isinstance(value, list): return [resolved_schema(x, base, seen, False) for x in value]
    if not isinstance(value, dict): return value
    if '$ref' in value:
        require('#' not in value['$ref'] and '://' not in value['$ref'], 'E_SCHEMA', 'Unsupported contract reference')
        return {**resolved_schema(value['$ref'], base, seen), **resolved_schema({k: v for k, v in value.items() if k != '$ref'}, base, seen)}
    return {k: resolved_schema(v, base, seen, False) for k, v in value.items()}


def obligations(spec):
    ins = resolved_schema(spec['input_schema'])
    params = resolved_schema(spec['parameter_schema'])
    outs = resolved_schema(spec['output_schema'])
    roles = {}
    for role, shape in ins.get('properties', {}).items():
        expected = {}
        for name, field in shape.get('properties', {}).items():
            if name in SEMANTIC_FIELDS:
                if 'const' in field: expected[name] = [str(field['const'])]
                elif 'enum' in field: expected[name] = [str(v) for v in field['enum']]
        roles[role] = {'required': role in ins.get('required', []), 'semantics': expected}
    return {'contract_id': spec['contract_id'], 'inputs': roles,
            'parameters': list(params.get('properties', {})),
            'outputs': spec['outputs']['core'].get('fields', []),
            'output_semantics': spec['outputs']['core'],
            'constraints': spec.get('semantic_constraints', []),
            'allowed_conversions': spec.get('allowed_conversions', []),
            'forbidden_conversions': spec.get('forbidden_conversions', []),
            'schema_sha256': digest({'spec': spec, 'input': ins, 'parameters': params, 'output': outs})}


def assess_mapping(cap, report):
    from biopack.packaging.planner import validate_evidence
    from biopack.validation import schema_validate
    spec = contract(cap['contract_id']); required = obligations(spec)
    mapping = cap.get('interface_mapping')
    if mapping is None:
        return {'status': 'not_run', 'reason': 'Historical classification has no structured mapping; reclassify before generating a new adapter.'}, None
    schema_validate(mapping, MAPPING)
    conflicts, missing = [], []

    def grounded(entries):
        if not entries: return False
        require(all(e['source_id'] in cap['source_ids'] for e in entries), 'E_EVIDENCE', 'Mapping evidence belongs to an unrelated source')
        validate_evidence(entries, report['sources'])
        return True

    def unique(items, key):
        require(len({x[key] for x in items}) == len(items), 'E_PLAN', 'Duplicate mapping field: ' + key)
        return {x[key]: x for x in items}

    inputs = unique(mapping['inputs'], 'role')
    require(set(inputs) <= set(required['inputs']), 'E_PLAN', 'Mapping invents public input roles')
    for role, expected in required['inputs'].items():
        if role not in inputs:
            missing.append('inputs.' + role); continue
        binding = inputs[role]
        if not binding['method_argument'].strip(): missing.append(role + ': original method argument')
        claims = unique(binding['semantics'], 'field')
        for field, values in expected['semantics'].items():
            claim = claims.get(field)
            if not claim or not grounded(claim['evidence']): missing.append(role + '.' + field); continue
            if not set(values) <= set(claim['accepted_values']):
                conflicts.append({'field': role + '.' + field, 'contract_values': values, 'method_values': claim['accepted_values']})
        for claim in claims.values(): grounded(claim['evidence'])
        if not binding['transformations']: missing.append(role + ': explicit transformation plan')
        for step in binding['transformations']:
            if not step['reason'].strip(): missing.append(role + ': transformation reason')
            if step['operation'] != 'identity' and not grounded(step['evidence']):
                missing.append(role + ': transformation evidence')
            elif step['evidence']: grounded(step['evidence'])
    for kind, key, target in [('parameters', 'parameter', required['parameters']), ('outputs', 'field', required['outputs'])]:
        bindings = unique(mapping[kind], key)
        require(set(bindings) <= set(target), 'E_PLAN', 'Mapping invents public ' + kind)
        for name in target:
            binding = bindings.get(name)
            if not binding or not grounded(binding['evidence']): missing.append(kind + '.' + name)
            elif not binding.get('method_argument', binding.get('method_result', '')).strip(): missing.append(kind + '.' + name + ': original binding')
    assessment = {'status': 'incompatible' if conflicts else 'needs_evidence' if missing else 'passed',
                  'conflicts': conflicts, 'missing': missing,
                  'evidence_level': 'model_interpretation_with_literal_source_grounding',
                  'scientific_fidelity': 'not_run', 'input_content': 'not_run',
                  'limitations': mapping['limitations']}
    snapshot = capture(report)
    plan = {'version': '1.0.0', 'capability_id': cap['capability_id'], 'contract_id': cap['contract_id'],
            'entrypoint': cap['entrypoint'], 'obligations': required, 'mapping': copy.deepcopy(mapping),
            'source_snapshot_sha256': snapshot['snapshot_sha256'], 'assessment': assessment,
            'repair_policy': 'Dependency/path/API/serialization fixes only. Frozen mapping, contracts and input bytes cannot be changed during repair.'}
    plan['plan_sha256'] = digest(plan)
    return assessment, plan


def attach_plans(classification, report):
    for cap in classification['capabilities']:
        if cap['status'] != 'matched': continue
        assessment, plan = assess_mapping(cap, report)
        cap['contract_assessment'] = assessment
        if plan: cap['execution_plan'] = plan
        if assessment['status'] in ('incompatible', 'needs_evidence'):
            cap.update(status='incompatible_profile' if assessment['status'] == 'incompatible' else 'ambiguous_profile',
                       rationale=cap['rationale'] + '；公共接口映射存在冲突或缺少来源证据，见 contract_assessment。')
    return classification


def verify_plan(plan, report=None):
    require(plan['plan_sha256'] == digest({k: v for k, v in plan.items() if k != 'plan_sha256'}), 'E_FROZEN', 'Execution plan changed')
    require(plan['assessment']['status'] == 'passed', 'E_CONTRACT_PLAN', 'Interface mapping did not pass')
    require(plan['obligations'] == obligations(contract(plan['contract_id'])), 'E_FROZEN', 'Contract schemas changed after planning')
    if report is not None:
        require(plan['source_snapshot_sha256'] == capture(report)['snapshot_sha256'], 'E_FROZEN', 'Source evidence changed after planning')


def preflight(plan, requests, output):
    from biopack.validation import validate_inputs
    verify_plan(plan)
    results = []
    for path in requests:
        path = Path(path).resolve()
        item = {'request': str(path), 'status': 'failed'}
        try:
            request = read_json(path)
            item['request_sha256'] = sha256(path)
            require(request['contract_id'] == plan['contract_id'], 'E_INCOMPATIBLE', 'Validation request has a different contract')
            spec, loaded = validate_inputs(request, path.parent)
            item['inputs'] = {role: {'path': str(resolve(path.parent, d['path'])), 'sha256': d['sha256'],
                                    'declared_semantics': {k: d[k] for k in SEMANTIC_FIELDS if k in d}}
                              for role, d in request['inputs'].items()}
            item.update(status='passed', validator=spec['validators']['input'],
                        semantic_origin='request_and_file_metadata_consistency; biological_origin_not_independently_verified')
            del loaded
        except (BioPackError, OSError, ValueError, KeyError) as exc:
            item['error'] = {'code': getattr(exc, 'code', 'E_INPUT'), 'message': str(exc)}
        results.append(item)
    receipt = {'version': '1.0.0', 'plan_sha256': plan['plan_sha256'],
               'status': 'passed' if results and all(r['status'] == 'passed' for r in results) else 'failed',
               'requests': results, 'runtime_execution': 'not_run', 'scientific_fidelity': 'not_run'}
    write_json(output, receipt)
    return receipt


def verify_preflight(receipt):
    require(receipt['status'] == 'passed', 'E_INPUT_PREFLIGHT', 'Inputs failed preflight; no model repair of user data')
    for item in receipt['requests']:
        require(sha256(item['request']) == item['request_sha256'], 'E_FROZEN', 'Request changed after preflight')
        for inp in item['inputs'].values():
            require(sha256(inp['path']) == inp['sha256'], 'E_FROZEN', 'Input changed after preflight')
