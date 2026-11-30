"""Post-run release of byte-identical input copies, never source or results.

This storage policy is fixed equally for all experimental arms before freeze.
Requests, generated code, outputs, failed work/cache and logs remain untouched.
"""
import json
from pathlib import Path
import re

from biopack import process
from biopack.common import read_json, write_json, sha256, require


def active_mounts():
    p = process.run(['docker', 'ps', '-q'], capture_output=True, text=True, timeout=30)
    require(p.returncode == 0, 'E_RUNTIME_HOST', 'Cannot establish active container inventory')
    if not p.stdout.split():
        return []
    p = process.run(['docker', 'inspect', *p.stdout.split()], capture_output=True, text=True, timeout=30)
    require(p.returncode == 0, 'E_RUNTIME_HOST', 'Incomplete mount inventory; retain input copies')
    return [m['Source'].replace('\\', '/').rstrip('/') for c in json.loads(p.stdout) for m in c.get('Mounts', [])]


def plan_release(job_root, job, request, mounts):
    root, job, request = Path(job_root).resolve(), Path(job).resolve(), Path(request).resolve()
    require(job.parent == root and re.fullmatch('[a-f0-9]{32}', job.name), 'E_PATH', 'Not an immediate scheduler job directory')
    inputs = job / 'inputs'
    require(inputs.resolve() == inputs and not inputs.is_symlink(), 'E_PATH', 'Input directory cannot redirect outside its job')
    host = inputs.as_posix()
    linux = '/mnt/' + inputs.drive[0].lower() + host[2:] if inputs.drive else host
    for mounted in mounts:
        require(not any(path == mounted or path.startswith(mounted + '/') or mounted.startswith(path + '/')
                        for path in (host, linux)), 'E_ACTIVE_INPUT', 'A running container still mounts the input copy')
    request_hash = sha256(request)
    require(sha256(job / 'run/original-request.json') == request_hash, 'E_REQUEST', 'Job belongs to a different request')
    rows = []
    for role, desc in read_json(request)['inputs'].items():
        require(re.fullmatch('[a-zA-Z0-9_]+', role), 'E_PATH', 'Unexpected input role')
        source = (request.parent / desc['path']).resolve()
        candidates = [(source, inputs / (role + source.suffix), desc['sha256'])]
        if desc.get('index'):
            index = (request.parent / desc['index']).resolve()
            candidates.append((index, inputs / (role + '.index'), desc.get('index_sha256') or sha256(index)))
        for source, target, expected in candidates:
            require(not source.is_relative_to(root) and target.resolve().parent == inputs and not target.is_symlink(),
                    'E_PATH', 'Source must be retained outside job storage; no redirected copy')
            require(source.is_file() and target.is_file(), 'E_INPUT_MISSING', 'Keep copies when source or staging is unavailable')
            require(sha256(source) == expected and sha256(target) == expected, 'E_CHECKSUM', 'Keep changed source or staged bytes')
            rows.append(dict(source=str(source), copy=str(target), sha256=expected, bytes=target.stat().st_size))
    require(len({r['copy'] for r in rows}) == len(rows), 'E_PATH', 'Ambiguous copy ownership')
    return dict(status='verified_before_release', request_sha256=request_hash, files=rows,
                preserved=['original datasets', 'request receipts', 'all logs/results', 'work/cache including failures'])


def release(job_root, job, request):
    receipt = Path(job) / 'run/input-release.json'
    require(not receipt.exists(), 'E_OUTPUT_EXISTS', 'Release receipt exists')
    # Complete preflight over every file before the first unlink.
    record = plan_release(job_root, job, request, active_mounts())
    write_json(receipt, record)
    for row in record['files']:
        Path(row['copy']).unlink()
        row['released'] = True
        write_json(receipt, record)
    record['status'] = 'passed_regenerable_copies_released'
    write_json(receipt, record)
    return dict(status=record['status'], receipt=str(receipt), receipt_sha256=sha256(receipt),
                bytes_released=sum(r['bytes'] for r in record['files']))


def run_with_receipt(run, job_root, *args, **kwargs):
    root = Path(job_root).resolve()
    before = set(root.iterdir()) if root.exists() else set()
    result = run(*args, **kwargs)
    request, output = Path(args[1]), Path(args[2])
    rows = []
    for job in sorted(set(root.iterdir()) - before):
        try:
            rows.append(release(root, job, request))
        except Exception as exc:
            rows.append(dict(status='blocked_copies_retained', job=str(job), code=getattr(exc, 'code', 'E_STORAGE'), error=str(exc)))
    write_json(output / 'input-storage-receipt.json', dict(policy='release_verified_input_copies_after_run_v1', jobs=rows,
        scientific_result_modified=False, original_inputs_deleted=False))
    return result
