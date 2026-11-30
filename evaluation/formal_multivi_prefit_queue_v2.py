"""Serial post-failure instrumentation after existing finite experiment queues."""
from datetime import datetime,timezone
import os
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from evaluation.native_container import run
from evaluation.formal_serial_recovery_v3 import idle

SSD=ROOT/'artifacts/formal-recovery-20261126'


def main():
    out=SSD/'multivi-prefit-diagnostics-02';out.mkdir(exist_ok=False)
    code=out/'code';code.mkdir()
    for source in (ROOT/'evaluation/multivi_prefit_capture.py',SSD/'multiome-original-references-03/code/multivi_original_full.py'):
        shutil.copyfile(source,code/source.name)
    files={str(p):sha256(p) for p in code.iterdir()}
    record=dict(status='waiting_for_existing_experiment_queues',started_utc=datetime.now(timezone.utc).isoformat(),
        driver_sha256=sha256(__file__),diagnostic_files=files,planned=8,runs=[],
        full_scientific_fits=0,original_scripts_modified=False,comparator_modified=False,
        prior_attempt_report_sha256=sha256(SSD/'multivi-prefit-diagnostics-01/report.json'),
        environment_fix='Bind existing per-run writable work directory at /cache, matching original runtime; image defines NUMBA_CACHE_DIR=/cache/numba',
        prior_driver_sha256=sha256(ROOT/'evaluation/formal_multivi_prefit_queue.py'),
        intent='Post-failure initial-state comparison only. Not original-method acceptance or new automatic success.')
    write_json(out/'report.json',record);start=time.monotonic()
    try:
        gate=SSD/'heldout-batch-plan-04/batch.json'
        while not gate.is_file() or read_json(gate).get('status') not in ('completed_eligible_attempts_and_recorded_blocked_rows','interrupted_incomplete'):
            require(time.monotonic()-start<5*86400,'E_UPSTREAM_TIMEOUT','Bounded five-day wait expired');time.sleep(10)
        record['gate_sha256']=sha256(gate);record['status']='running_diagnostics';write_json(out/'report.json',record)
        refs=read_json(SSD/'multiome-original-references-03/report.json')
        cases=[(0,'adapter','17',1),(0,'reference','17',1)]
        cases += [(1,mode,seed,repeat) for mode,seed in [('adapter',None),('adapter','17'),('reference','17')] for repeat in (1,2)]
        with process.runtime_session():
            for idx,mode,hash_seed,repeat in cases:
                idle()
                for name,value in files.items():require(sha256(name)==value,'E_FROZEN','Diagnostic script changed')
                source=refs['runs'][idx];ds=source['dataset'];dest=out/f'{ds}_{mode}_{hash_seed or "unset"}_{repeat}';dest.mkdir()
                inputs=ROOT/'.runtime/formal-native-staging-20261126/multivi03'/ds
                req=read_json(source['request']);original_hash=sha256(source['request'])
                for role,descriptor in req['inputs'].items():
                    file=inputs/Path(descriptor['path'].replace('\\','/')).name
                    require(sha256(file)==descriptor['sha256'],'E_CHECKSUM','Full diagnostic input changed')
                    descriptor['path']='/inputs/'+file.name
                write_json(dest/'request.json',req);work=dest/'work';work.mkdir()
                row=dict(dataset=ds,mode=mode,python_hash_seed=hash_seed,repeat=repeat,status='running',
                         original_request_sha256=original_hash,mapped_request_sha256=sha256(dest/'request.json'),output=str(dest))
                record['runs'].append(row);write_json(out/'report.json',record);tick=time.monotonic()
                command=['docker','run','--rm','--network','none','--read-only','--user','65532:65532',
                    '--cap-drop','ALL','--security-opt','no-new-privileges','--cpus','4','--memory','12288m',
                    '--tmpfs','/tmp:rw,size=128m','--workdir','/work','-e','HOME=/work','-e','TMPDIR=/work',
                    '-e','OMP_NUM_THREADS=4','-e','OPENBLAS_NUM_THREADS=4']
                if hash_seed is not None:command+=['-e','PYTHONHASHSEED='+hash_seed]
                for path,target,ro in [(inputs,'/inputs',True),(code,'/code',True),(dest,'/outputs',False),(work,'/work',False),(work,'/cache',False)]:
                    command+=['--mount',f'type=bind,source={path},target={target}'+(',readonly' if ro else '')]
                command+=['--entrypoint','python','sha256:936be2b475cbfd975543689486e7f0f3b8d0685d27e41fa02a88a6a85cbf8927',
                    '/code/multivi_prefit_capture.py',mode,'/outputs/request.json','/outputs']
                try:
                    with (dest/'runtime.log').open('w',encoding='utf8') as log:result=run(command,log,600,row)
                    require(result.returncode==0 and (dest/'prefit.json').is_file(),'E_DIAGNOSTIC','Pre-fit capture failed')
                    require(read_json(dest/'prefit.json')['training_performed'] is False,'E_DIAGNOSTIC','Unexpected scientific fit')
                    row.update(status='captured_not_analysis',capture_sha256=sha256(dest/'prefit.json'))
                except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_DIAGNOSTIC'),error=str(exc))
                row['elapsed_seconds']=time.monotonic()-tick;write_json(out/'report.json',record)
        record['status']='prefit_diagnostics_complete' if all(r['status']=='captured_not_analysis' for r in record['runs']) else 'incomplete_diagnostics'
    except Exception as exc:record.update(status='blocked_diagnostics',code=getattr(exc,'code','E_DIAGNOSTIC'),error=str(exc))
    record['ended_utc']=datetime.now(timezone.utc).isoformat();write_json(out/'report.json',record)
    print(record['status'],flush=True)
    if record['status'] in ('prefit_diagnostics_complete','incomplete_diagnostics'):
        from evaluation.formal_multivi_prefit_compare import compare
        compare(out,SSD/'multivi-prefit-comparison-02')


if __name__=='__main__':main()
