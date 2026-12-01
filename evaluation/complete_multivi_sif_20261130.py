"""New development SIF execution; retained historical comparison remains failed."""
from pathlib import Path
from datetime import datetime, timezone
import json, os, shutil, sys, time, subprocess, uuid

ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc9'
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(CORE));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.study import verify_files
from biopack.packaging.controller import convert_sif
from biopack.execution import run
from evaluation.multivi_compare import compare

BASE=ROOT/'artifacts/gpb-capability-execution-20261130'
OUT=BASE/'multivi-sif-01'
STUDY=Path('D:/BioPack/formal-study-20261125')
DELIVERY=Path('D:/BioPack/gpb-capability-study-20261130/multivi-images-01')


def prepare():
    require(not OUT.exists(),'E_OUTPUT_EXISTS','Preserve earlier attempt');OUT.mkdir(parents=True)
    lock=read_json(STUDY/'multiome-selection-02/lock.json')
    audit=read_json(ROOT/'artifacts/native-followup-20261128/multivi-unobserved-audit-01.json')
    require(audit['historical_fidelity_failure_retained'] and audit['retained_adapter_comparison']['status']=='passed','E_EVIDENCE','Repeated original not qualified')
    references=[ROOT/'artifacts/formal-recovery-20261126/multiome-original-references-03'/lock['datasets'][0]['id'],
                ROOT/'artifacts/native-followup-20261128/series-01/multivi-unobserved/output']
    files={}
    for folder in ('biopack','task_specs','taxonomy','data_types','extensions','interfaces'):
        for p in (CORE/folder).rglob('*'):
            if p.is_file() and '__pycache__' not in p.parts:files[str(p)]=sha256(p)
    extra=[Path(__file__),ROOT/'evaluation/multivi_compare.py',ROOT/'artifacts/native-followup-20261128/multivi-unobserved-audit-01.json']
    for ds,ref in zip(lock['datasets'],references):
        extra.append(Path(ds['request']))
        require(sha256(ds['request'])==ds['request_sha256'],'E_FROZEN','Original request changed')
        for n in ('reference.tsv','rna_features.txt','atac_features.txt'):extra.append(ref/n)
    for p in extra:files[str(p)]=sha256(p)
    plan=dict(status='frozen_before_new_sif_execution',created_utc=datetime.now(timezone.utc).isoformat(),
        method=lock['methods'][0],datasets=lock['datasets'],references=list(map(str,references)),files=files,
        interpretation='Development portability attempt using unchanged first original and separately repeated second original. Historical failed comparison is retained and not replaced. No automatic-packaging claim.',
        tolerance={'rtol':1e-4,'atol':1e-5},max_wall_seconds=18000,
        cpu_activity='Controller preparation and source review may proceed concurrently; these observed wall times are not isolated performance comparisons.',
        helper='sha256:b6cfd29a50841ab4d0cf93cf1e1aede560a07262ebdb1ae0c333e25aaa967ae1')
    write_json(OUT/'protocol.json',plan)


def worker():
    plan=read_json(OUT/'protocol.json');verify_files(plan['files']);method=plan['method']
    report=dict(status='running',protocol_sha256=sha256(OUT/'protocol.json'),runs=[],new_native_fits=0,
        historical_fidelity_failure_retained=True,started_utc=datetime.now(timezone.utc).isoformat(),
        runtime_scope='Native SingularityCE in nonroot offline Docker helper; direct HPC not_run')
    save=lambda:write_json(OUT/'report.json',report);save();start=time.monotonic()
    try:
        DELIVERY.mkdir(parents=True,exist_ok=False)
        prior=STUDY/'multiome-images-01';export=read_json(prior/'export.json')
        require(export['image_id']==method['image_id'] and sha256(prior/'image.docker.tar')==export['sha256'],'E_CHECKSUM','Original archive changed')
        for n in ('image.docker.tar','export.json'):shutil.copyfile(prior/n,DELIVERY/n)
        builder=read_json(STUDY/'bounded-sif-calibration-01/report.json')['builder_image_id']
        with process.runtime_session():
            artifacts=convert_sif(method['image_id'],DELIVERY,dict(sif_builder_image=builder,sif_tmpfs_mb=4096,build_timeout_seconds=1800))
        report['artifacts']=artifacts;save();require(artifacts['sif']['status']=='passed','E_BUILD','SIF conversion failed')
        active=OUT/'image.sif';shutil.copyfile(DELIVERY/'image.sif',active)
        require(sha256(active)==artifacts['sif']['sha256'],'E_CHECKSUM','SIF staging changed')
        os.environ['BIOPACK_JOB_ROOT']=str(ROOT/'.runtime/multivi-sif-20261130')
        for ds,reference in zip(plan['datasets'],plan['references']):
            verify_files({p:h for p,h in plan['files'].items() if p==str(ds['request']) or p.startswith(str(reference))})
            target=OUT/ds['id'];row=dict(dataset=ds['id'],status='running',request_sha256=sha256(ds['request']),reference=reference,output=str(target));report['runs'].append(row);save();tick=time.monotonic()
            try:
                with process.runtime_session():
                    result=run(method['tool_record']['tool_id'],ds['request'],target,'singularity',image=str(active),tool_record=method['tool_record'],runtime_helper=plan['helper'])
                require(result['status']=='passed','E_ANALYSIS',str(result.get('errors')))
                row.update(analysis='passed',result_sha256=sha256(target/'result.json'),comparison=compare(target,reference),status='passed')
            except Exception as exc:
                row.update(status='failed',code=getattr(exc,'code','E_FIDELITY'),error=str(exc))
            finally:row['elapsed_seconds']=time.monotonic()-tick;save()
        verify_files(plan['files'])
        report['status']='passed_development_portability' if len(report['runs'])==2 and all(r['status']=='passed' for r in report['runs']) else 'failed'
    except Exception as exc:report.update(status='failed',code=getattr(exc,'code','E_RUNTIME'),error=str(exc))
    finally:report.update(ended_utc=datetime.now(timezone.utc).isoformat(),elapsed_seconds=time.monotonic()-start);save()
    print(report['status'],flush=True)


def main():
    if '--worker' in sys.argv:worker();return
    require(shutil.disk_usage('E:/').free>12*1024**3,'E_STORAGE','Insufficient SSD staging reserve')
    require(not process.check_output(['docker','ps','-q'],text=True,timeout=45).strip(),'E_ACTIVE_JOB','Another job active')
    prepare();tag='multivi-sif-'+uuid.uuid4().hex
    with process.runtime_session(),(OUT/'stdout.log').open('wb') as log,(OUT/'stderr.log').open('wb') as err:
        child=subprocess.Popen([sys.executable,'-X','utf8',str(Path(__file__).resolve()),'--worker'],stdout=log,stderr=err,cwd=ROOT,env={**os.environ,'BIOPACK_CONSOLE_JOB_ID':tag},creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        state={'status':'running','pid':child.pid,'label':tag};write_json(OUT/'supervisor.json',state)
        try:child.wait(timeout=18000);state.update(status='finished',returncode=child.returncode)
        except (subprocess.TimeoutExpired,KeyboardInterrupt):
            subprocess.run(['taskkill','/PID',str(child.pid),'/T','/F'],capture_output=True);state['status']='interrupted_or_timeout'
        finally:
            ids=process.check_output(['docker','ps','-q','--filter','label=biopack.console.job='+tag],text=True,timeout=45).split()
            for cid in ids:process.run(['docker','rm','--force',cid],check=True,timeout=45)
            state['owned_containers_cleaned']=ids;write_json(OUT/'supervisor.json',state)
    print(state,flush=True)


if __name__=='__main__':main()
