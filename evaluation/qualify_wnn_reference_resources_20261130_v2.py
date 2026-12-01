"""Separate native reference run with a declared future globals memory allowance.

The frozen direct-original programs, scientific parameters and comparator stay
byte-identical. This is development resource qualification, not a repair to or
replacement of a recorded parent result. It may be used by a later explicit
recovery only after the parent terminates and its own outcome is retained.
"""
from pathlib import Path
from datetime import datetime,timezone
import json,os,sys,time
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc14'
sys.path.insert(0,str(CORE));sys.path.insert(1,str(ROOT));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.study import verify_files


def main():
    base=Path('D:/BioPack/gpb-capability-study-20261130')
    out=base/'wnn-resource-native-02';out.mkdir(exist_ok=False)
    selection=ROOT/'artifacts/gpb-capability-execution-20261130/wnn-selection-03'
    lock=read_json(selection/'lock.json');verify_files(lock['files'])
    parent=base/'wnn-attempt-03';bp=parent/'package/methods/paired_rna_atac_wnn/bundle.json';bundle=read_json(bp)
    reqpath=Path(lock['requests'][1]);req=read_json(reqpath);reference=out/'output';reference.mkdir()
    failed=parent/'package/methods/paired_rna_atac_wnn/attempt-4be89d38/test-1/logs/wnn.R.log'
    message=failed.read_text(encoding='utf8',errors='replace')
    require('future.globals.maxSize' in message,'E_PREFLIGHT','Documented native resource guard required')
    probe=ROOT/'artifacts/gpb-capability-execution-20261130/wnn-future-resource-probe-01/report.json'
    require(read_json(probe)['status']=='passed_resource_option_probe','E_PREFLIGHT','Native environment setting not verified')
    maxbytes=req['execution']['memory_mb']*1024**2
    protocol=dict(driver_sha256=sha256(__file__),selection_lock_sha256=sha256(selection/'lock.json'),request=str(reqpath),request_sha256=sha256(reqpath),
        image_id=bundle['image_id'],parent_bundle_sha256=sha256(bp),
        reference_files={str(ROOT/f'evaluation/gpb_capability_wnn_reference.{ext}'):sha256(ROOT/f'evaluation/gpb_capability_wnn_reference.{ext}') for ext in ('py','R')},
        comparator_sha256=sha256(ROOT/'evaluation/gpb_capability_wnn_compare.py'),environment={'R_FUTURE_GLOBALS_MAXSIZE':str(maxbytes)},
        rationale='Prior generated native call on the same full second input exceeded the 500 MiB default future export check. Apply the declared request memory allowance without changing the algorithm.',
        prior_failure_log=str(failed),prior_failure_log_sha256=sha256(failed),option_probe=str(probe),option_probe_sha256=sha256(probe),
        target_dataset=1,new_native_fits=1,new_model_calls=0,scientific_code_changed=False,
        concurrency='Wait for parent WNN and featureCounts standalone jobs; prior parallel qualification stopped at host memory guard',wait_reports=[str(base/'wnn-attempt-03/report.json'),str(ROOT/'artifacts/gpb-capability-execution-20261130/featurecounts-example-delivery-01/report.json')],minimum_host_available_bytes=2*1024**3,timeout_seconds=req['execution']['timeout_seconds']+180)
    write_json(out/'protocol.json',protocol)
    report=dict(status='queued',started_utc=datetime.now(timezone.utc).isoformat(),protocol_sha256=sha256(out/'protocol.json'),
        parent_at_declaration=read_json(parent/'report.json')['status'],dataset=1,request=str(reqpath),image_id=bundle['image_id'],output=str(reference),
        environment=protocol['environment'],new_native_fits=0,new_model_calls=0,parent_changed=False)
    save=lambda:write_json(out/'report.json',report);save();queued=time.monotonic();start=None;name='biopack-wnn-resource-native-02';child=None
    try:
        while any(not Path(p).is_file() or read_json(p).get('status') in ('running','queued') for p in protocol['wait_reports']):
            require(time.monotonic()-queued<18000,'E_QUEUE_TIMEOUT','Prior full-data job still active');time.sleep(20)
        require(sha256(__file__)==protocol['driver_sha256'],'E_FROZEN','Queued reference driver changed')
        verify_files(lock['files']);start=time.monotonic();report.update(status='running',queue_wait_seconds=start-queued,new_native_fits=1,native_started_utc=datetime.now(timezone.utc).isoformat());save()
        argv=['docker','run','--name',name,'--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges',
            '--cpus',str(req['execution']['cpus']),'--memory',str(req['execution']['memory_mb'])+'m','--memory-swap',str(req['execution']['memory_mb'])+'m',
            '--tmpfs','/tmp:rw,size=1024m','--label','biopack.case=wnn-resource-native-02']
        mounts=[(reqpath,'/inputs/request.json'),(ROOT/'evaluation/gpb_capability_wnn_reference.py','/reference.py'),(ROOT/'evaluation/gpb_capability_wnn_reference.R','/reference.R')]
        targets={'rna':'rna.h5ad','atac':'atac.h5ad','pairs':'pairs.tsv'}
        for role,descriptor in req['inputs'].items():mounts.append((descriptor['path'],'/inputs/'+targets[role]))
        for src,dst in mounts:argv+=['--mount',f'type=bind,source={src},target={dst},readonly']
        argv+=['--mount',f'type=bind,source={reference},target=/outputs','-e','HOME=/tmp','-e','TMPDIR=/outputs','-e','OMP_NUM_THREADS=1','-e','OPENBLAS_NUM_THREADS=1','-e','MKL_NUM_THREADS=1','-e','NUMBA_NUM_THREADS=1',
            '-e','R_FUTURE_GLOBALS_MAXSIZE='+str(maxbytes),'--entrypoint','/usr/local/bin/python',bundle['image_id'],'/reference.py','--request','/inputs/request.json','--output','/outputs']
        with (out/'native.log').open('wb') as stream:
            child=process.Popen(argv,stdout=stream,stderr=process.STDOUT)
            while child.poll() is None:
                require(time.monotonic()-start<protocol['timeout_seconds'],'E_TIMEOUT','Bounded native resource run expired')
                # Read the active project host only; do not start unrelated WSL installations.
                memory=process.check_output(['wsl.exe','--distribution',process.wsl_distribution(),'--user','biopack','--exec','cat','/proc/meminfo'],text=True,timeout=20)
                available=int(next(line.split()[1] for line in memory.splitlines() if line.startswith('MemAvailable:')))*1024
                report['minimum_observed_host_available_bytes']=min(report.get('minimum_observed_host_available_bytes',available),available)
                require(available>=protocol['minimum_host_available_bytes'],'E_RESOURCE_GUARD','Host memory reserve reached')
                time.sleep(5)
            report['returncode']=child.wait()
        require(report['returncode']==0,'E_REFERENCE','Native call failed; retain original log')
        verify_files(lock['files']);require(sha256(__file__)==protocol['driver_sha256'],'E_FROZEN','Driver changed')
        required=['native_graph.mtx','native_umap.tsv','native_cells.tsv','native_pca.tsv','native_lsi.tsv','native_rna_features.txt','native_atac_features.txt','native-session.txt']
        report['outputs']={name:sha256(reference/name) for name in required}
        report.update(status='passed_native_resource_execution',scientific_comparison='not_run',scope='Actual independent original call with explicit resource option; not acceptance of a method or alteration of the parent attempt')
    except Exception as exc:report.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
    finally:
        inspect=process.run(['docker','inspect',name],capture_output=True,timeout=30)
        (out/'container-inspect.json').write_bytes(inspect.stdout)
        process.run(['docker','rm','--force',name],capture_output=True,timeout=30)
        if child is not None and child.poll() is None:child.kill();child.wait()
        report.update(ended_utc=datetime.now(timezone.utc).isoformat(),elapsed_seconds=time.monotonic()-start if start is not None else None);save()
    print(report['status'],report.get('error',''),flush=True)


if __name__=='__main__':
    with process.runtime_session():main()
