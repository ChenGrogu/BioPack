"""Audit and archive an already-tested desktop directory without private state."""
import argparse
import hashlib
import json
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import zipfile

ROOT=Path(__file__).resolve().parents[1]
def sha(p):
    with p.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--package',type=Path,required=True);parser.add_argument('--wheel',type=Path,required=True);args=parser.parse_args()
    package=args.package.resolve();out=package.parent
    # First verify the exact payload that was tested, before adding documentation.
    previous=json.loads((package/'package-manifest.json').read_text(encoding='utf-8'))
    for row in previous['files']:
        p=package/row['path']
        if not p.is_file() or sha(p)!=row['sha256']:raise ValueError('Changed or missing tested package file: '+row['path'])
    shutil.copy2(ROOT/'integrations/desktop/python-windows-lock.json',package/'resources/python-windows-lock.json')
    mcp={'mcpServers':{'biopack':{'command':'<BioPack folder>/resources/python/python.exe','args':['-m','biopack.mcp_server'],
         'env':{'BIOPACK_CONNECTION_FILE':'<BioPack data folder>/connection.json'}}}}
    (package/'resources/mcp.config.example.json').write_text(json.dumps(mcp,indent=2),encoding='utf-8')
    (package/'resources/runtime.config.example.json').write_text('{"wsl_distribution": ""}\n',encoding='utf-8')
    private={'auth.json','connection.json','token','model-settings.json','desktop-settings.json','pyvenv.cfg','cookies','login data'}
    files=sorted(p for p in package.rglob('*') if p.is_file() and p.name!='package-manifest.json')
    for p in files:
        if p.name.lower() in private or p.suffix in ('.sqlite','.sqlite3','.db') or p.is_symlink():raise ValueError('Unexpected private state: '+str(p))
    previous['files']=[{'path':p.relative_to(package).as_posix(),'sha256':sha(p),'size_bytes':p.stat().st_size} for p in files]
    previous['audit']='Compared tested file receipts, then added public dependency lock and credential-free configuration examples. No personal state files or links.'
    (package/'package-manifest.json').write_text(json.dumps(previous,indent=2),encoding='utf-8')
    archive=out/(package.name+'-Windows-x64.zip')
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in files+[package/'package-manifest.json']:z.write(p,Path(package.name)/p.relative_to(package))
    wheel=out/args.wheel.name;shutil.copy2(args.wheel,wheel)
    # Git's tracked source plus the explicitly added desktop implementation.
    names=set(subprocess.check_output(['git','ls-files'],cwd=ROOT,text=True).splitlines())
    names.update(['biopack/desktop_service.py','scripts/build-desktop.py','scripts/finalize-desktop.py',
                  'evaluation/desktop_smoke.cjs','evaluation/desktop_service_smoke.py','evaluation/desktop_transport_smoke.py',
                  'evaluation/tests/test_desktop_service.py','docs/desktop-standalone.html','docs/desktop-standalone.md','docs/release-0.8.5.dev20.md'])
    names.update(p.relative_to(ROOT).as_posix() for p in (ROOT/'integrations/desktop').rglob('*') if p.is_file() and 'node_modules' not in p.parts)
    spec=importlib.util.spec_from_file_location('source_release_policy',ROOT/'scripts/make-release.py')
    policy=importlib.util.module_from_spec(spec);spec.loader.exec_module(policy)
    for folder in ('biopack','agent','adapters','data_types','evaluation','tests','examples','extensions','integrations','interfaces','runtimes','scripts','task_specs','taxonomy','tools','docs'):
        for directory,dirs,files_in_dir in os.walk(ROOT/folder):
            parent=Path(directory)
            dirs[:]=[d for d in dirs if policy.included(parent/d,ROOT)]
            names.update((parent/n).relative_to(ROOT).as_posix() for n in files_in_dir if policy.included(parent/n,ROOT))
    source=out/(package.name+'-source.zip');source_rows=[]
    with zipfile.ZipFile(source,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name in sorted(names):
            p=ROOT/name
            if not p.is_file() or not policy.included(p,ROOT) or any(x in ('.git','__pycache__','node_modules','.venv','results','dist','manuscript') for x in p.relative_to(ROOT).parts):continue
            if p.name.lower() in private or p.suffix in ('.pyc','.sqlite','.sqlite3','.db','.sif','.deb'):continue
            z.write(p,Path('BioPack-source')/name);source_rows.append({'path':name,'sha256':sha(p)})
        z.writestr('BioPack-source/source-manifest.json',json.dumps(source_rows,indent=2))
    rows=[{'file':p.name,'sha256':sha(p),'size_bytes':p.stat().st_size} for p in (archive,source,wheel)]
    (out/(package.name+'-SHA256.txt')).write_text('\n'.join(r['sha256']+'  '+r['file'] for r in rows)+'\n',encoding='utf-8')
    (out/(package.name+'-release.json')).write_text(json.dumps({'files':rows,'package_files':len(files),'source_files':len(source_rows),'signed':False},indent=2),encoding='utf-8')
    print(json.dumps(rows,indent=2))
if __name__=='__main__':main()
