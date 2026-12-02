"""Create a clean local engineering handoff; never collect controller credentials."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile
import tomllib
import re
import os

DIRECTORIES=('biopack','agent','adapters','data_types','docs','evaluation','tests','examples','extensions',
             'figures','integrations','interfaces','research','runtimes','scripts','task_specs','taxonomy','tools')
ROOT_FILES=('README.md','README.zh-CN.md','CURRENT.md','AGENTS.md','pyproject.toml','setup.py','requirements.lock','.dockerignore','.gitignore','.gitattributes',
            'agent.config.example.yaml','agent.api.config.example.yaml','config.example.yaml',
            'Install-BioPack.cmd','Start-BioPack.cmd','Start-Research-Preparation.cmd','Open-Merged-Workbench.cmd','Install-BioPack-Codex.cmd','acceptance.json','acceptance-ui.json')
EXCLUDE={'.git','__pycache__','node_modules','.pytest_cache','.venv','.runtime','.bootstrap','model-credentials','_plotdeps',
         'auth.json','connection.json','model-settings.json','token','playwright-report','test-results'}
EXCLUDED_SUFFIXES={'.pyc','.pyo','.sif','.tar','.tiff','.db','.sqlite','.sqlite3'}


def included(path, source):
    """Exclude private state and links, including directory links/junctions."""
    relative=path.relative_to(source)
    lowered=[part.lower() for part in relative.parts]
    if any(part in EXCLUDE or part.startswith('.env') for part in lowered):return False
    # Figure previews can leave Chromium user profiles with extensionless cookies,
    # login stores and tokens. Never archive hidden runtime directories or a
    # browser profile even when it lives under an otherwise public source folder.
    for parent in (path,*path.parents):
        if parent==source:break
        if parent.is_dir() and parent.name.startswith('.') and parent.name!='.github':return False
        if parent.is_dir() and (parent/'pyvenv.cfg').is_file():return False
        if parent.is_dir() and ((parent/'Local State').is_file() or ((parent/'Preferences').is_file() and (parent/'History').is_file())):return False
    if path.suffix.lower() in EXCLUDED_SUFFIXES:return False
    if path.name.lower().endswith(('-wal','-shm','-journal')):return False
    if lowered[0]=='biopack' and '_resources' in lowered:return False
    for candidate in (path,*path.parents):
        if candidate==source:break
        if candidate.is_symlink() or getattr(candidate,'is_junction',lambda:False)():return False
        if candidate.resolve()!=candidate.absolute():return False
    return path.resolve().is_relative_to(source.resolve())


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def build_release(source,out):
    source=Path(source).resolve();out=Path(out).resolve()
    if out==source or any(out.is_relative_to(source/name) for name in DIRECTORIES):
        raise ValueError('Release output must be outside collected source directories')
    out.mkdir(parents=True,exist_ok=True)
    version=tomllib.loads((source/'pyproject.toml').read_text(encoding='utf8'))['project']['version'] if (source/'pyproject.toml').exists() else '0.8.1'
    if not re.fullmatch(r'\d+\.\d+\.\d+(?:rc\d+|\.dev\d+)?',version):raise ValueError('Release requires a numeric version with optional rc/dev suffix')
    target=out/('BioPack-'+version);target.mkdir(exist_ok=False)
    files=[source/n for n in ROOT_FILES if (source/n).is_file()]
    for name in DIRECTORIES:
        # Prune excluded and linked directories before traversal, including
        # dangling Windows junctions. Post-enumeration filtering is too late.
        for current,dirs,names in os.walk(source/name,followlinks=False):
            parent=Path(current)
            dirs[:]=[d for d in dirs if included(parent/d,source)]
            files.extend(parent/n for n in names if (parent/n).is_file())
    rows=[]
    for path in sorted(files):
        relative=path.relative_to(source)
        if not included(path,source):continue
        dst=target/relative;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dst)
        rows.append({'path':relative.as_posix(),'sha256':digest(dst),'size_bytes':dst.stat().st_size})
    evidence_files=[source/'artifacts/engineering-release-acceptance.json',
                    source/'artifacts/engineering-081-acceptance.json',
                    source/'artifacts/acceptance-before-081.json']
    evidence_files.extend(sorted((source/'artifacts').glob('arena-*/acceptance.json')))
    # This curated receipt directory contains no connection files, credentials,
    # database, raw model prompts, uploads or build contexts.
    workbench=source/'artifacts/workbench-development-20261130'
    evidence_files.extend(sorted(p for p in workbench.rglob('*') if p.is_file() and p.suffix in ('.json','.log','.png')))
    preparation=source/'results/research-preparation-20261202'
    evidence_files.extend(sorted(p for p in preparation.rglob('*') if p.is_file() and p.suffix in ('.json','.log','.xml')))
    method_sets=source/'results/benchmark-method-set-20261202'
    evidence_files.extend(sorted(p for p in method_sets.rglob('*') if p.is_file() and p.suffix in ('.json','.log','.xml')))
    pdf_repair=source/'results/workbench-pdf-repair-20261202'
    evidence_files.extend(sorted(p for p in pdf_repair.rglob('*') if p.is_file() and p.suffix in ('.json','.log','.xml')))
    upgrade=source/'results/workbench-upgrade-20261202'
    evidence_files.extend(sorted(p for p in upgrade.rglob('*') if p.is_file() and p.suffix in ('.json','.log','.xml')))
    for evidence in evidence_files:
        if evidence.is_file() and included(evidence,source):
            dst=target/evidence.relative_to(source);dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(evidence,dst)
            rows.append({'path':dst.relative_to(target).as_posix(),'sha256':digest(dst),'size_bytes':dst.stat().st_size})
    manifest={'version':version,'scope':'source, default data/interface definitions, method knowledge, tests and documentation; images and controller state delivered separately',
              'private_state_included':False,
              'exclusion_policy':'Path/name exclusions; not a full-content credential audit',
              'files':rows}
    (target/'release-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    archive=out/('BioPack-'+version+'-source.zip')
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as zipped:
        for p in sorted(target.rglob('*')):
            if p.is_file():zipped.write(p,p.relative_to(out).as_posix())
    receipt={'source_archive':archive.name,'sha256':digest(archive),'size_bytes':archive.stat().st_size,'files':len(rows)}
    (out/'release.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
    return receipt


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True)
    args=parser.parse_args()
    print(json.dumps(build_release(Path(__file__).resolve().parents[1],args.output)))


if __name__=='__main__':main()
