"""Validate proposed tool arguments against the pinned project context.

This is planning-time preflight only. Execution still checks the live project,
uploads and methods; a model suggestion never grants access or starts a job.
"""
import json
from biopack.common import require
from biopack.interfaces.registry import validate_config
from .schemas import TOOLS

REFERENCE_KINDS = {
    'source_ref': {'paper'}, 'source_refs': {'paper', 'repository'},
    'request_refs': {'request'}, 'data_refs': {'input'}, 'input_ref': {'input'},
    'method_ref': {'method'}, 'interface_method_ref': {'method'},
}


def check_suggestions(result, context):
    records = {(r['id'], r['version']): r for r in context.get('records', [])}
    jobs = {c['job_id'] for c in context.get('calls', []) if c.get('job_id')}
    jobs.update(r.get('body', {}).get('job_id') for r in records.values()
                if r.get('kind') == 'execution')
    for suggestion in result['suggestions']:
        tool = suggestion['tool']
        require(tool in TOOLS, 'E_TOOL_ARGUMENT', 'Unknown suggested tool')
        args = TOOLS[tool][0].model_validate(json.loads(suggestion['arguments_json'])).model_dump(exclude_none=True)
        for name, value in args.items():
            if name in REFERENCE_KINDS or name == 'refs':
                for ref in value if isinstance(value, list) else [value]:
                    record = records.get((ref['id'], ref['version']))
                    require(record is not None, 'E_TOOL_ARGUMENT', f'{name}: record ID/version is absent from this project context')
                    if name in REFERENCE_KINDS:
                        require(record['kind'] in REFERENCE_KINDS[name], 'E_TOOL_ARGUMENT',
                                f'{name}: expected {sorted(REFERENCE_KINDS[name])}, received {record["kind"]}. '
                                'A user message or requirement is not an uploaded JSON task request.')
            elif name in ('job_id', 'previous_job_id'):
                require(value in jobs, 'E_TOOL_ARGUMENT', f'{name}: job is absent from this project context')
        if 'interfaces' in args:
            validate_config(args['interfaces'])
        # Only schema defaults are serialized here. Invalid references are never
        # deleted or silently substituted; the model must issue a corrected plan.
        suggestion['arguments_json'] = json.dumps(args, ensure_ascii=False)
    return result
