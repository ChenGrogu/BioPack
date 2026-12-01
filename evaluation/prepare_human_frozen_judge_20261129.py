"""Coordinator-only: restore exact frozen sources without overwriting the project."""
from pathlib import Path
import shutil
import sys
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require


def main():
    archive=ROOT/'artifacts/formal-recovery-20261126/frozen-experiment-materials-01/frozen-source-reference-evidence.zip'
    require(sha256(archive)=='12cf8ee08d68e86699299caf8ce4955487997d5b23f968fc7cf8164e9464c12a','E_FROZEN','Frozen source archive changed')
    dest=ROOT/'artifacts/gpb-next-stage-20261129/coordinator-frozen-judge-01';dest.mkdir(exist_ok=False)
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            p=(dest/name).resolve();require(p.is_relative_to(dest.resolve()),'E_PATH','Archive path escape')
        z.extractall(dest)
    manifest=read_json(dest/'manifest.json');lock=read_json(dest/'lock.json')
    require(sha256(dest/'lock.json')==manifest['lock_sha256'],'E_FROZEN','Lock bytes changed')
    filemap={}
    for row in manifest['entries']:
        path=dest/row['member'];require(sha256(path)==row['sha256']==lock['files'][row['original_path']],'E_FROZEN','Archived file mismatch')
        filemap[row['original_path']]=dict(path=str(path),sha256=row['sha256'])
    for name in ('human_external_judge.py','human_baseline_log.py','human_external_judge_relocated.py'):
        target=dest/'project/evaluation'/name;target.parent.mkdir(exist_ok=True)
        require(not target.exists(),'E_COLLISION','Do not replace archived evaluator')
        shutil.copyfile(ROOT/'evaluation'/name,target)
    # The protocol archive intentionally contains only files bound by the lock;
    # package markers are inert, added solely for importing the frozen modules.
    for name in ('biopack/__init__.py','evaluation/__init__.py'):
        p=dest/'project'/name
        if not p.exists():p.write_text('"""Frozen evaluation import namespace; no analysis code."""\n',encoding='utf8')
    shutil.copyfile(ROOT/'evaluation/run_human_frozen_judge.py',dest/'run-judge.py')
    write_json(dest/'file-map.json',filemap)
    write_json(dest/'preparation.json',dict(status='passed_frozen_source_restore',lock_sha256=sha256(dest/'lock.json'),
        archived_files=len(filemap),external_full_inputs=len(manifest['external_full_inputs']),
        helper_files={name:sha256(dest/'project/evaluation'/name) for name in ('human_external_judge.py','human_baseline_log.py','human_external_judge_relocated.py')},
        scientific_execution='not_run',human_measurements='not_run',not_for_operator=True,
        meaning='Exact archived source hashes; file locations change, scientific validators and reference comparisons do not'))
    print(dest)


if __name__=='__main__':main()
