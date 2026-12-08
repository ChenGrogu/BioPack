"""Build the Windows desktop from a clean wheel and vendored CPython dependencies.

No controller state, virtualenv, operator registry or model credential is copied.
The generated package inventory includes dependency versions and SHA256 receipts.
"""
import argparse
import hashlib
import json
import importlib.metadata
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PYTHON_VERSION = '3.13.17'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def download(url, target):
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix('.part')
        with urllib.request.urlopen(url, timeout=90) as source, temporary.open('wb') as out:
            shutil.copyfileobj(source, out)
        temporary.replace(target)
    return {'url': url, 'file': target.name, 'sha256': sha(target), 'size_bytes': target.stat().st_size}


def run(args, **kw):
    print('Running: ' + ' '.join(map(str, args)), flush=True)
    subprocess.run(list(map(str, args)), check=True, **kw)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--work', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--package-only', action='store_true')
    args = parser.parse_args()
    work, output = args.work.resolve(), args.output.resolve()
    work.mkdir(parents=True, exist_ok=True); output.mkdir(parents=True, exist_ok=True)
    stage = work / 'stage'
    wheelhouse = work / 'wheels'
    version = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['project']['version']
    if not args.package_only:
        if stage.exists():
            raise SystemExit('Use a fresh --work folder to preserve earlier build attempts.')
        stage.mkdir(); wheelhouse.mkdir()
        runtime = stage / 'python'; runtime.mkdir()
        archive = work / f'python-{PYTHON_VERSION}-embed-amd64.zip'
        record = download(f'https://www.python.org/ftp/python/{PYTHON_VERSION}/{archive.name}', archive)
        with zipfile.ZipFile(archive) as zipped:
            zipped.extractall(runtime)
        (runtime / 'python313._pth').write_text('python313.zip\n.\nLib/site-packages\nimport site\n', encoding='utf-8')
        source = work / 'wheel-source'
        source.mkdir()
        for name in ('biopack','task_specs','data_types','taxonomy','tools','interfaces','agent','extensions'):
            shutil.copytree(ROOT/name, source/name, ignore=shutil.ignore_patterns('__pycache__','*.pyc','_resources'))
        for name in ('fixtures','irena','interfaces','atac-insertions'):
            if (ROOT/'examples'/name).exists():
                shutil.copytree(ROOT/'examples'/name, source/'examples'/name, ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        for name in ('pyproject.toml','setup.py','requirements.lock','README.md','docs/output-semantics.md','docs/core-interfaces.md','runtimes/Dockerfile'):
            destination = source/name
            destination.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(ROOT/name,destination)
        snapshot = [{'path':p.relative_to(source).as_posix(),'sha256':sha(p)} for p in sorted(source.rglob('*')) if p.is_file()]
        (work/'source-freeze.json').write_text(json.dumps(snapshot,indent=2),encoding='utf-8')
        run([sys.executable, '-m', 'pip', 'wheel', '--no-deps', '--wheel-dir', wheelhouse, str(source)], cwd=work)
        wheel = next(wheelhouse.glob('biopack*.whl'))
        lock = ROOT/'integrations/desktop/python-windows-lock.json'
        constraints = []
        if lock.exists():
            frozen = json.loads(lock.read_text(encoding='utf-8'))
            if frozen['python'] != PYTHON_VERSION:
                raise SystemExit('Refresh the dependency lock explicitly for a different Python runtime.')
            target = work/'constraints.txt'
            target.write_text('\n'.join(x['name']+'=='+x['version'] for x in frozen['dependencies']),encoding='utf-8')
            constraints = ['--constraint',target]
        run([sys.executable, '-m', 'pip', 'install', '--target', runtime / 'Lib/site-packages',
             '--platform', 'win_amd64', '--python-version', '3.13', '--only-binary=:all:',
             '--no-compile', '--report', work / 'dependency-install.json', *constraints, str(wheel)+'[web,agent,mcp]'])
        if lock.exists():
            expected = {x['name'].lower().replace('_','-'):x for x in frozen['dependencies']}
            actual = {x['metadata']['name'].lower().replace('_','-'):x for x in json.loads((work/'dependency-install.json').read_text(encoding='utf-8'))['install'] if x['metadata']['name']!='biopack-rna-atac'}
            if set(actual)!=set(expected) or any(actual[k]['download_info']['archive_info']['hashes']['sha256']!=expected[k]['sha256'] for k in expected):
                raise SystemExit('Resolved dependency wheel bytes differ from the frozen Windows lock.')
            shutil.copy2(lock,stage/'python-windows-lock.json')
        # Inventory is measured from the installed target, not inferred from requirements.
        inventory = sorted([{'name':d.metadata['Name'],'version':d.version} for d in importlib.metadata.distributions(path=[str(runtime/'Lib/site-packages')])], key=lambda x:x['name'].lower())
        (stage / 'python-packages.json').write_text(json.dumps(inventory,indent=2), encoding='utf-8')
        # Keep original third-party licenses and runtime NOTICE files in place.
        (stage / 'runtime-source.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
        (stage / 'wheel-receipt.json').write_text(json.dumps({'file':wheel.name,'sha256':sha(wheel),'version':version}, indent=2), encoding='utf-8')
        for name in ('agent.api.config.example.yaml','agent.config.example.yaml','config.example.yaml'):
            shutil.copy2(ROOT / name, stage / name)
        shutil.copy2(ROOT / 'docs/desktop-standalone.html', stage / 'USER-GUIDE.html')
        shutil.copy2(ROOT / 'docs/desktop-standalone.md', stage / 'USER-GUIDE.md')
        for name in ('desktop-runtime-setup.md','desktop-runtime-setup.zh-CN.md'):
            shutil.copy2(ROOT / 'docs' / name, stage / name)
        shutil.copy2(ROOT / 'integrations/desktop/desktop-agent.api.example.yaml', stage / 'desktop-agent.api.example.yaml')
        for name in ('sif-builder','singularity-helper'):
            destination = stage / 'runtime-helpers' / name
            destination.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / 'runtimes' / name / 'Dockerfile', destination / 'Dockerfile')
    git_archive = work / 'MinGit-2.56.1.2-64-bit.zip'
    git_record = download('https://github.com/git-for-windows/git/releases/download/v2.56.1.windows.2/' + git_archive.name, git_archive)
    if git_record['sha256'] != 'e9a9cad9be796c049d2bf709aadb728d85615011675b8e0c67548bda66f30d28':
        raise SystemExit('MinGit upstream SHA256 mismatch')
    if not (stage / 'git').exists():
        with zipfile.ZipFile(git_archive) as zipped:
            zipped.extractall(stage / 'git')
    (stage / 'git-source.json').write_text(json.dumps(git_record, indent=2), encoding='utf-8')
    env = {**os.environ, 'BIOPACK_DESKTOP_STAGE':str(stage),'BIOPACK_DESKTOP_OUTPUT':str(output),
           'CSC_IDENTITY_AUTO_DISCOVERY':'false'}
    run(['npm.cmd','exec','electron-builder','--','--config','electron-builder.cjs','--win','--x64','--dir'], cwd=ROOT / 'integrations/desktop', env=env)
    package = output / 'win-unpacked'
    (package / 'BioPack-CLI.cmd').write_text('@echo off\r\n"%~dp0resources\\python\\python.exe" -m biopack %*\r\n', encoding='utf-8')
    shutil.copy2(stage / 'USER-GUIDE.html', package / 'READ-ME.html')
    shutil.copy2(stage / 'USER-GUIDE.md', package / 'READ-ME.md')
    rows = [{'path':p.relative_to(package).as_posix(),'size_bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(package.rglob('*')) if p.is_file()]
    receipt = {'version':version,'platform':'windows-x64','python':PYTHON_VERSION,'signed':False,
               'private_state_included':False,'files':rows}
    (package / 'package-manifest.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
    print(json.dumps({'package':str(package),'files':len(rows)},indent=2))


if __name__ == '__main__':
    main()
