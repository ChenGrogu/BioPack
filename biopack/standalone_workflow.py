"""Offline JSON task DAG launcher, using only Python's standard library.

Each node uses its delivered run.py and frozen image validators. There is no
untyped analyze endpoint and no model or package installation on the target.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


def read(path): return json.loads(Path(path).read_text(encoding='utf-8'))
def write(path, data): Path(path).write_text(json.dumps(data, indent=2), encoding='utf-8')
def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''): h.update(chunk)
    return h.hexdigest()


def launch(manifest, output, runtime):
    manifest, output = Path(manifest).resolve(), Path(output).resolve()
    if output.exists() and any(output.iterdir()): raise ValueError('Output must be empty')
    nodes = read(manifest)['nodes']; pending = {n['id']: n for n in nodes}
    if len(pending) != len(nodes) or not nodes: raise ValueError('Empty or duplicate nodes')
    if not all(re.fullmatch('[a-zA-Z][a-zA-Z0-9_-]*', k) for k in pending): raise ValueError('Invalid node ID')
    ordered = []
    while pending:
        ready = [n for n in pending.values() if all(e['from'] in ordered for e in n.get('connections', {}).values())]
        if not ready: raise ValueError('Cycle or missing predecessor')
        for node in ready: ordered.append(node['id']); del pending[node['id']]
    lookup = {n['id']: n for n in nodes}; results = {}
    output.mkdir(parents=True, exist_ok=True)
    report = {'status': 'running', 'manifest_sha256': digest(manifest), 'runtime': runtime, 'nodes': {}, 'connections': []}
    for key in ordered:
        node = lookup[key]; folder = output / key; folder.mkdir()
        try:
            source = (manifest.parent / node['request']).resolve(); req = read(source)
            for desc in req['inputs'].values():
                for field in ('path', 'index'):
                    if field in desc: desc[field] = str((source.parent / desc[field]).resolve())
            for role, edge in node.get('connections', {}).items():
                upstream = results[edge['from']]
                if upstream['status'] != 'passed': raise ValueError('Upstream failed')
                artifact = upstream['outputs'][edge.get('output', 'core')]
                if artifact['format'] != req['inputs'][role]['format']: raise ValueError('Connection format mismatch')
                root = output / edge['from'] / 'result'; path = (root / artifact['path']).resolve()
                if not path.is_relative_to(root) or digest(path) != artifact['sha256']: raise ValueError('Invalid upstream artifact')
                req['inputs'][role].update(path=str(path), sha256=artifact['sha256'])
                report['connections'].append({'from': edge['from'], 'to': key, 'role': role, 'sha256': artifact['sha256'], 'transformation': None})
            request = folder / 'request.json'; write(request, req)
            bundle = (manifest.parent / node['bundle']).resolve()
            command = [sys.executable, str(bundle.with_name('run.py')), '--bundle', str(bundle), '--request', str(request), '--output', str(folder / 'result'), '--runtime', runtime]
            with (folder / 'launcher.log').open('w', encoding='utf-8') as log:
                code = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
            result = read(folder / 'result/result.json')
            if code or result['status'] != 'passed': raise RuntimeError('Node failed; inspect result and launcher.log')
            results[key] = result
            report['nodes'][key] = {'status': 'passed', 'request_sha256': digest(request), 'output': str(folder / 'result')}
        except Exception as exc:
            results[key] = {'status': 'failed'}
            report['nodes'][key] = {'status': 'failed', 'error': str(exc)}
        print(key, report['nodes'][key]['status'], flush=True)
        write(output / 'workflow.json', report)
    report['status'] = 'passed' if all(n['status'] == 'passed' for n in report['nodes'].values()) else 'failed'
    write(output / 'workflow.json', report)
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', default=str(Path(__file__).with_name('workflow.json')))
    parser.add_argument('--output', required=True)
    parser.add_argument('--runtime', choices=['docker', 'apptainer', 'singularity'], default='docker')
    args = parser.parse_args()
    raise SystemExit(launch(args.manifest, args.output, args.runtime))
