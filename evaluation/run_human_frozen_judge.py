"""Run only from the restored coordinator directory; never issue to operators."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent


def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
    return h.hexdigest()


def main(a):
    mapping=json.loads((ROOT/'file-map.json').read_text());lock_path=ROOT/'lock.json'
    lock=json.loads(lock_path.read_text());prep=json.loads((ROOT/'preparation.json').read_text())
    if sha(lock_path)!=prep['lock_sha256']:raise ValueError('Frozen lock changed')
    for name,h in prep['helper_files'].items():
        if sha(ROOT/'project/evaluation'/name)!=h:raise ValueError('Coordinator helper changed')
    def verify(files):
        for name,expected in files.items():
            row=mapping.get(name);path=Path(row['path']) if row else Path(name)
            if row and row['sha256']!=expected:raise ValueError('Frozen mapping identity mismatch')
            if sha(path)!=expected:raise ValueError('Frozen source/input changed: '+name)
            # Data, source receipts and reference outputs consumed by absolute
            # historical paths must still match. Only Python/schema library
            # files are imported from the restored project tree.
            engine=bool(row and row['path'].replace('\\','/').split('/project/',1)[-1].split('/',1)[0] in
                        ('biopack','evaluation','task_specs','data_types','taxonomy','interfaces','extensions','tools'))
            if row and not engine and sha(name)!=expected:raise ValueError('Live data/reference location differs: '+name)
    verify(lock['files'])
    os.environ['BIOPACK_ROOT']=str(ROOT/'project');sys.path.insert(0,str(ROOT/'project'))
    from evaluation import human_external_judge as original
    from evaluation import human_external_judge_relocated as relocated
    from biopack import process
    # All 1174 expected digests are retained; only library source resolution
    # points to exact archived bytes instead of the newer production checkout.
    original.verify_files=verify
    if a.preflight:
        print(json.dumps(dict(status='passed_frozen_judge_preflight',files=len(lock['files']),
            biopack_root=os.environ['BIOPACK_ROOT'],human_measurements='not_run',scientific_analysis=False)))
        return
    for key in ('case','submission','journal','output','relocated_casepack'):
        if not getattr(a,key):raise ValueError('Missing --'+key.replace('_','-'))
    document=json.loads(Path(a.submission).read_text())
    archive=Path(a.submission).resolve().parent/document['docker_archive']['path']
    if sha(archive)!=document['docker_archive']['sha256']:raise ValueError('Submitted Docker archive changed')
    with process.runtime_session():
        with archive.open('rb') as stream:
            process.run(['docker','load'],stdin=stream,check=True,timeout=900)
        result=relocated.judge(lock_path,a.case,a.submission,a.journal,a.output,a.relocated_casepack)
    print(result['status'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--preflight',action='store_true')
    for key in ('case','submission','journal','output','relocated-casepack'):p.add_argument('--'+key)
    main(p.parse_args())
