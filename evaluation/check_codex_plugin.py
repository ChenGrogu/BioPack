"""Validate and install the local plugin in an isolated, credential-free Codex test home."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.request
from jsonschema import Draft202012Validator
from biopack.common import ROOT, write_json


def main():
    report = {'schema': [], 'cli': [], 'scope': 'Isolated local plugin install and MCP configuration; no user global configuration changed, no marketplace publication'}
    for name in ('plugin', 'mcp'):
        url = f'https://agent-plugins.org/schemas/1.0.0/{name}.schema.json'
        with urllib.request.urlopen(url, timeout=30) as response:
            schema = json.load(response)
        path = ROOT / 'integrations/codex' / f'{name}.json'
        Draft202012Validator(schema).validate(json.loads(path.read_text(encoding='utf-8')))
        report['schema'].append({'file': str(path.relative_to(ROOT)), 'schema_url': url, 'status': 'passed'})
    test_home = ROOT / 'artifacts/codex-plugin-test-home'
    test_home.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, 'CODEX_HOME': str(test_home), 'PATH': str(Path(sys.executable).parent) + os.pathsep + os.environ['PATH']}
    executable = shutil.which('codex')
    for args in (['plugin', 'marketplace', 'add', str(ROOT), '--json'], ['plugin', 'add', 'biopack@biopack-local', '--json'], ['plugin', 'list', '--json'], ['mcp', 'add', 'biopack', '--', str(Path(sys.executable).parent / ('biopack-mcp.exe' if os.name == 'nt' else 'biopack-mcp'))], ['mcp', 'list', '--json']):
        result = subprocess.run([executable, *args], env=env, capture_output=True, text=True, encoding='utf-8', timeout=60)
        report['cli'].append({'command': args, 'status': 'passed' if result.returncode == 0 else 'failed', 'returncode': result.returncode, 'stdout': result.stdout, 'stderr': result.stderr})
        write_json(ROOT / 'artifacts/codex-plugin-validation.json', report)
    report['status'] = 'passed' if all(c['status'] == 'passed' for c in report['cli']) else 'partial'
    write_json(ROOT / 'artifacts/codex-plugin-validation.json', report)
    print(report['status'])


if __name__ == '__main__':
    main()
