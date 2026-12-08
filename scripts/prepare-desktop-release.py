"""Publishable desktop assets from a verified package and a committed source tree.

Only public documentation/configuration is refreshed. The existing package and
its acceptance records are never modified. No network or publication is performed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = {'auth.json', 'connection.json', 'token', 'model-settings.json',
           'desktop-settings.json', 'pyvenv.cfg', 'cookies', 'login data', '.env'}


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def public_path(name):
    p = Path(name)
    if p.name.lower() in PRIVATE or p.suffix in ('.sqlite', '.sqlite3', '.db', '.vhdx', '.sif', '.deb'):
        raise ValueError('Non-public release path: ' + name)
    if any(part.lower() in ('.git', '.venv', 'node_modules', 'desktop-profile', 'model-credentials') for part in p.parts):
        raise ValueError('Non-public release directory: ' + name)


def archive_directory(directory, destination):
    with zipfile.ZipFile(destination, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as out:
        for p in sorted(directory.rglob('*')):
            if p.is_symlink():
                raise ValueError('Release symlink: ' + str(p))
            if p.is_file():
                name = p.relative_to(directory).as_posix()
                public_path(name)
                out.write(p, directory.name + '/' + name)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--package', type=Path, required=True)
    parser.add_argument('--wheel', type=Path, required=True)
    parser.add_argument('--acceptance', type=Path, required=True)
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    package = args.package.resolve()
    output = args.output.resolve()
    if output.exists():
        raise ValueError('Use a new output directory; earlier attempts are retained')
    # The release source must come from a commit. Unrelated local files are ignored.
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    old_manifest = json.loads((package / 'package-manifest.json').read_text(encoding='utf-8'))
    for row in old_manifest['files']:
        path = package / row['path']
        if not path.is_file() or sha(path) != row['sha256']:
            raise ValueError('Tested package changed: ' + row['path'])
    receipt = json.loads((package / 'resources/wheel-receipt.json').read_text(encoding='utf-8'))
    if sha(args.wheel) != receipt['sha256']:
        raise ValueError('The wheel differs from the tested embedded installation')
    output.mkdir(parents=True)
    staged = output / package.name
    shutil.copytree(package, staged)
    updates = {
        'docs/desktop-standalone.md': ['READ-ME.md', 'resources/USER-GUIDE.md'],
        'docs/desktop-standalone.html': ['READ-ME.html', 'resources/USER-GUIDE.html'],
        'docs/desktop-runtime-setup.md': ['desktop-runtime-setup.md', 'resources/desktop-runtime-setup.md'],
        'docs/desktop-runtime-setup.zh-CN.md': ['desktop-runtime-setup.zh-CN.md', 'resources/desktop-runtime-setup.zh-CN.md'],
        'integrations/desktop/desktop-agent.api.example.yaml': ['resources/desktop-agent.api.example.yaml'],
        'runtimes/sif-builder/Dockerfile': ['resources/runtime-helpers/sif-builder/Dockerfile'],
        'runtimes/singularity-helper/Dockerfile': ['resources/runtime-helpers/singularity-helper/Dockerfile'],
    }
    for source, targets in updates.items():
        committed = subprocess.check_output(['git', 'show', commit + ':' + source], cwd=ROOT)
        for name in targets:
            target = staged / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(committed)
    allowed = {target for targets in updates.values() for target in targets}
    unchanged = 0
    for row in old_manifest['files']:
        if row['path'] not in allowed:
            if sha(staged / row['path']) != row['sha256']:
                raise ValueError('Executable payload changed: ' + row['path'])
            unchanged += 1
    files = sorted(p for p in staged.rglob('*') if p.is_file() and p.name != 'package-manifest.json')
    old_manifest['files'] = [{'path': p.relative_to(staged).as_posix(), 'size_bytes': p.stat().st_size, 'sha256': sha(p)} for p in files]
    old_manifest['release_documentation'] = {'date': '2026-12-08', 'commit': commit,
        'tested_manifest_sha256': sha(package / 'package-manifest.json'), 'unchanged_files': unchanged,
        'refreshed_public_files': sorted(allowed), 'application_rebuilt': False}
    write(staged / 'package-manifest.json', old_manifest)
    source_zip = output / (package.name + '-source.zip')
    subprocess.run(['git', 'archive', '--format=zip', '--prefix=BioPack-source/', '-o', str(source_zip), commit], cwd=ROOT, check=True)
    with zipfile.ZipFile(source_zip) as source, zipfile.ZipFile(args.wheel) as wheel:
        source_bytes = {name.removeprefix('BioPack-source/'): source.read(name) for name in source.namelist() if not name.endswith('/')}
        for name in source_bytes:
            public_path(name)
        # Runtime code in the source archive must match the tested wheel; Git may normalize EOLs.
        checked = 0
        for name in wheel.namelist():
            if not name.startswith('biopack/') or name.endswith('/'):
                continue
            original = name.removeprefix('biopack/_resources/') if name.startswith('biopack/_resources/') else name
            if original not in source_bytes:
                raise ValueError('Wheel file missing from committed source: ' + original)
            a, b = wheel.read(name), source_bytes[original]
            if a != b and a.replace(b'\r\n', b'\n') != b.replace(b'\r\n', b'\n'):
                raise ValueError('Committed source differs from tested wheel: ' + original)
            checked += 1
    wheel_target = output / args.wheel.name
    shutil.copy2(args.wheel, wheel_target)
    validation = output / 'validation'
    validation.mkdir()
    evidence = {'ui-04/checks.json': 'desktop-ui.json', 'service-checks-02.json': 'service-lifecycle.json',
                'mcp-check.json': 'mcp.json', 'docker-transport/acceptance.json': 'docker-transport.json',
                'ui-04/desktop-english.png': 'desktop-english.png'}
    for original, name in evidence.items():
        shutil.copy2(args.evidence / original, validation / name)
    acceptance = json.loads(args.acceptance.read_text(encoding='utf-8'))
    acceptance['desktop_ui']['evidence'] = 'validation/desktop-ui.json'
    acceptance['service_lifecycle']['evidence'] = 'validation/service-lifecycle.json'
    acceptance['release'] = {'commit': commit, 'documentation_date': '2026-12-08', 'wheel_sha256': sha(wheel_target),
        'wheel_source_files_checked': checked, 'unchanged_package_files': unchanged,
        'original_acceptance_sha256': sha(args.acceptance), 'runtime_changes': False,
        'scope': 'Documentation/configuration refresh; prior executable payload and separate validation statuses retained.'}
    acceptance_target = output / (package.name + '-acceptance.json')
    write(acceptance_target, acceptance)
    shutil.copy2(acceptance_target, validation / 'acceptance.json')
    (validation / 'README.md').write_text('# Desktop validation evidence\n\nMeasured on the developer Windows machine. UI/service checks and Docker transport are separate from scientific method validation. See acceptance.json for failed attempts, limitations and not-run checks. Original full logs remain in the project evidence archive. The copied JSON receipts and screenshot are unchanged; only the release acceptance maps their public paths.\n', encoding='utf-8')
    evidence_zip = output / (package.name + '-validation.zip')
    archive_directory(validation, evidence_zip)
    desktop_zip = output / (package.name + '-Windows-x64.zip')
    archive_directory(staged, desktop_zip)
    setup = output / (package.name + '-Setup.html')
    shutil.copy2(staged / 'READ-ME.html', setup)
    artifacts = [desktop_zip, source_zip, wheel_target, evidence_zip, acceptance_target, setup]
    rows = []
    for p in artifacts:
        if p.suffix in ('.zip', '.whl'):
            with zipfile.ZipFile(p) as zipped:
                bad = zipped.testzip()
                if bad:
                    raise ValueError('ZIP CRC failed: ' + bad)
        rows.append({'file': p.name, 'sha256': sha(p), 'size_bytes': p.stat().st_size})
    index = output / (package.name + '-release.json')
    write(index, {'version': '0.8.5.dev20', 'tag': 'v0.8.5-dev.20', 'commit': commit,
                 'files': rows, 'signed': False, 'prerelease': True})
    (output / (package.name + '-SHA256.txt')).write_text(''.join(row['sha256'] + '  ' + row['file'] + '\n' for row in rows) + sha(index) + '  ' + index.name + '\n', encoding='utf-8')
    print(json.dumps({'status': 'passed', 'commit': commit, 'files': rows}, indent=2))


if __name__ == '__main__':
    main()
