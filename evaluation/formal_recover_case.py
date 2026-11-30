"""New, explicitly selected attempts after infrastructure interruptions.

Uses the frozen original request, image, native reference and tolerances. Previous
reports are never edited. A recovery is not another independent dataset or method.
"""
import argparse
import os
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.study import freeze,execute,verify_files
from evaluation import native_container

ROOT=Path('D:/BioPack/formal-study-20261125')
GROUPS={'atac':('atac-binary-selection-01','atac-binary-analysis-01',3600),
        'multiome':('multiome-selection-01','multiome-analysis-01',7200)}


def recover(group,stage,dataset,method,attempt,analysis_report=None,output_root=None,job_root=None):
    selection,analysis,timeout=GROUPS[group];selection=ROOT/selection
    lock=read_json(selection/'lock.json');verify_files(lock['files'])
    ds=next(d for d in lock['datasets'] if d['id']==dataset)
    m=next(m for m in lock['methods'] if m['id']==method)
    require(ds['contract_id']==m['contract_id'],'E_CONTRACT','Mismatched recovery case')
    destination_root=Path(output_root) if output_root else ROOT
    destination_root.mkdir(parents=True,exist_ok=True)
    dest=destination_root/f'{group}-{stage}-recovery-{attempt:02d}';dest.mkdir(exist_ok=False)
    protocol=read_json(selection/'protocol.json')
    write_json(dest/'recovery.json',dict(source_lock=str(selection/'lock.json'),source_lock_sha256=sha256(selection/'lock.json'),
        stage=stage,dataset=dataset,method=method,driver_sha256=sha256(__file__),
        reason='New development attempt following recorded WSL runtime interruption; no scientific parameter, reference or tolerance changes',
        independent_dataset_increment=0,manual_intervention='Developer initiates explicit retry; not fully automatic heldout success'))
    os.environ['BIOPACK_JOB_ROOT']=str(Path(job_root) if job_root else ROOT/'runtime-jobs')
    if stage=='analysis':
        plan=read_json(selection/'manifest.json');plan['study_id']+=f'_recovery_{attempt:02d}'
        plan['datasets']=[d for d in plan['datasets'] if d['id']==dataset]
        plan['methods']=[x for x in plan['methods'] if x['id']==method]
        write_json(dest/'manifest.json',plan);freeze(dest/'manifest.json',dest/'lock.json')
        return execute(dest/'lock.json',dest/'analysis')
    report=Path(analysis_report) if analysis_report else ROOT/analysis/'report.json'
    case=next(r for r in read_json(report)['runs'] if r['dataset']==dataset and r['method']==method)
    require(case['status']=='passed','E_UPSTREAM','Adapter result must pass before original comparison')
    out=dest/'reference';out.mkdir();work=out/'work';work.mkdir();start=time.monotonic()
    row=dict(dataset=dataset,method=method,output=str(out),status='not_run',analysis_report=str(report),analysis_report_sha256=sha256(report))
    row['native_transport_sha256']=sha256(native_container.__file__)
    write_json(dest/'report.json',dict(status='running',runs=[],planned=1,formal_heldout=False))
    try:
        verify_files(protocol['reference_files'])
        cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges','--cpus','4','--memory','12288m',
             '--tmpfs','/tmp:rw,size=128m','--workdir','/work','-e','HOME=/work','-e','TMPDIR=/work','-e','OMP_NUM_THREADS=4','-e','OPENBLAS_NUM_THREADS=4','-e','PYTHONHASHSEED=17']
        inputs=Path(ds['request']).parent if group=='atac' else ROOT/'multiome-data-02'/dataset
        for src,target,ro in [(inputs,'/inputs',True),(selection/'reference','/reference',True),(out,'/outputs',False),(work,'/work',False),(work,'/cache',False),(Path(ds['request']),'/request.json',True)]:
            cmd+=['--mount',f'type=bind,source={src},target={target}'+(',readonly' if ro else '')]
        if group=='atac':
            script='atac_reference_signac.py' if m['family']=='Signac' else 'atac_reference_snap_canonical.py'
            python='python' if m['family']=='Signac' else '/opt/snap-env/bin/python'
            cmd+=['--entrypoint',python,m['image_id'],'/reference/'+script,'/inputs/'+Path(ds['request']).name,'/outputs']
            from atac_compare import compare
        else:
            cmd+=['--entrypoint','python',m['image_id'],'/reference/multivi_original_full.py','/request.json','/outputs']
            from multivi_compare import compare
        row['command']=cmd
        with process.runtime_session(),(out/'runtime.log').open('w',encoding='utf8') as log:
            r=native_container.run(cmd,log,timeout,row)
        row['returncode']=r.returncode;require(r.returncode==0,'E_REFERENCE','Native call failed; see runtime.log')
        row['comparison']=compare(case['output'],out);row['status']=row['comparison']['status'];row['reference_sha256']=sha256(out/'reference.tsv')
    except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
    row['elapsed_seconds']=time.monotonic()-start
    write_json(dest/'report.json',dict(status=row['status'],runs=[row],formal_heldout=False,planned=1))
    return {k:v for k,v in row.items() if k not in ('command','comparison')}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('group',choices=GROUPS);p.add_argument('stage',choices=['analysis','reference']);p.add_argument('--dataset',required=True);p.add_argument('--method',required=True);p.add_argument('--attempt',type=int,default=1);p.add_argument('--analysis-report');a=p.parse_args()
    print(recover(a.group,a.stage,a.dataset,a.method,a.attempt,a.analysis_report),flush=True)
