"""Execute installed catalogue examples without running scientific methods.

Fixtures are explicit validation examples, never successful method results.
Rejecting a broken request cannot satisfy an output-negative example.
"""
from pathlib import Path, PureWindowsPath
from biopack.common import ROOT, read_json, require, sha256, catalog, contract
from biopack.validation import schema_validate, validate_inputs, validate_output


def contained(base, relative):
    require(isinstance(relative, str) and bool(relative.strip()), 'E_CATALOG_EXAMPLE', 'Example path required')
    require(not Path(relative).is_absolute() and not PureWindowsPath(relative).drive,
            'E_CATALOG_EXAMPLE', 'Example paths must be relative')
    path = (Path(base) / relative).resolve()
    require(path.is_relative_to(Path(base).resolve()) and path.is_file(),
            'E_CATALOG_EXAMPLE', 'Example path missing or outside package')
    return path


def validate_example(entry, cid):
    path = contained(ROOT, entry['path'])
    require(sha256(path) == entry['sha256'], 'E_CATALOG_EXAMPLE', 'Example manifest changed')
    case = read_json(path)
    schema_validate(case, ROOT / 'data_types/validation_example.schema.json')
    require(case['contract_id'] == cid, 'E_CATALOG_EXAMPLE', 'Example interface differs from catalogue')
    request_path = contained(path.parent, case['request'])
    require(sha256(request_path) == case['request_sha256'], 'E_CATALOG_EXAMPLE', 'Example request changed')
    request = read_json(request_path)
    require(request.get('contract_id') == cid, 'E_CATALOG_EXAMPLE', 'Example request interface differs')
    for descriptor in request.get('inputs', {}).values():
        contained(request_path.parent, descriptor['path'])
        if descriptor.get('index'): contained(request_path.parent, descriptor['index'])
    if case['phase'] == 'output': contained(path.parent, case['output']['path'])
    row = dict(id=case['id'], contract_id=cid, expected=case['expected'], expected_phase=case['phase'],
               scope='synthetic_validation_only', phase='input', observed='not_run', code=None)
    try:
        _, loaded = validate_inputs(request, request_path.parent)
        if case['phase'] == 'output':
            row['phase'] = 'output'
            validate_output(request, loaded, case['output'], path.parent)
        row['observed'] = 'accepted'
    except Exception as exc:
        row.update(observed='rejected' if getattr(exc, 'code', None) else 'execution_error',
                   code=getattr(exc, 'code', None), message=str(exc))
    row['correct'] = (row['observed'] == case['expected'] and row['phase'] == case['phase']
                      and row['code'] == case['expected_error_code'])
    return row


def verify(contract_id=None):
    specs = [contract(contract_id)] if contract_id else catalog()
    rows = []; unavailable = []
    for spec in specs:
        entries = [e for e in spec.get('examples', []) if e.get('kind') == 'executable_content_example']
        if not entries:
            unavailable.append(spec['contract_id']); continue
        for entry in entries:
            rows.append(validate_example(entry, spec['contract_id']))
    return dict(status='passed' if rows and all(r['correct'] for r in rows) else 'failed' if rows else 'blocked',
                checks=rows, passed=sum(r['correct'] for r in rows), total=len(rows),
                profiles_checked=len({r['contract_id'] for r in rows}), profiles_without_executable_examples=unavailable,
                scientific_fits=0, container_analyses=0, lifecycle_promotion=False,
                scope='Installed synthetic input/output validation examples; not biological or method acceptance')
