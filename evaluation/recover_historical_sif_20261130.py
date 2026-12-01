"""Bounded artifact/runtime recovery; preserve the failed source-to-image attempt.

Reuse the exact generated adapter and OCI image. No model call, adapter edit,
original-method refit or change to scientific checks is allowed in this recovery.
"""
from pathlib import Path
from datetime import datetime,timezone
import json,os,sys,time,shutil
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc13'
sys.path.insert(0,str(CORE));sys.path.insert(1,str(ROOT));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.study import verify_files
from biopack.interfaces.registry import interface_scope
from biopack.execution import run
from evaluation.gpb_historical_paper_compare import compare


def main():
    base=Path('D:/BioPack/gpb-capability-study-20261130');art=ROOT/'artifacts/gpb-capability-execution-20261130'
    parent=base/'historical-paper-attempt-03';out=base/'historical-paper-attempt-04';out.mkdir(exist_ok=False)
    selection=art/'historical-paper-selection-03';lock=read_json(selection/'lock.json');old=read_json(parent/'report.json')
    require(old['status']=='failed' and old['error']=='Incomplete Docker/SIF','E_ACCEPTANCE','Expected retained conversion failure')
    original=parent/'package/methods/baron_rna_reprocessing/bundle.json';bundle=read_json(original)
    require(bundle['validation']['docker']=='passed' and bundle['artifacts']['docker_archive']['status']=='passed','E_ACCEPTANCE','Docker-qualified original image required')
    protocol=dict(driver_sha256=sha256(__file__),parent_report_sha256=sha256(parent/'report.json'),parent_bundle_sha256=sha256(original),selection_sha256=sha256(selection/'lock.json'),
        image_id=bundle['image_id'],oci_sha256=bundle['artifacts']['docker_archive']['sha256'],converter='sha256:18185bd3c60389a9a94d58e67356857a540be6388cb58e843faaf3b190ad3591',
        temporary_filesystem_mb=[8192,16384],conversion_timeout_seconds=1800,conversion_cpus=2,conversion_memory_mb=20480,
        repair_condition='Only an explicitly recorded temporary-space failure permits the 16384 MiB retry',new_model_calls=0,new_native_fits=0,manual_adapter_edits=[],
        wait_reports=[str(base/'wnn-attempt-03/report.json'),str(art/'featurecounts-example-delivery-01/report.json')])
    write_json(out/'recovery-protocol.json',protocol)
    report=dict(status='queued',attempt_type='development_artifact_recovery',started_utc=datetime.now(timezone.utc).isoformat(),selection_sha256=protocol['selection_sha256'],
        parent_failed_attempt=str(parent/'report.json'),parent_report_sha256=protocol['parent_report_sha256'],recovery_protocol_sha256=sha256(out/'recovery-protocol.json'),
        source_to_delivery_seconds=None,runs=[],conversions=[],manual_adapter_edits=[],new_model_calls=0,new_native_fits=0,automatic_unseen_claim=False,monetary_cost=None,
        timing_scope='Artifact recovery and runtime qualification timed separately; no successful single source-to-delivery endpoint inferred from failed parent')
    save=lambda:write_json(out/'report.json',report);save();wait=time.monotonic();start=None
    try:
        while any(not Path(p).is_file() or read_json(p).get('status') in ('running','queued') for p in protocol['wait_reports']):
            require(time.monotonic()-wait<18000,'E_QUEUE_TIMEOUT','Prior bounded jobs still active');time.sleep(20)
        require(sha256(__file__)==protocol['driver_sha256'],'E_FROZEN','Recovery driver changed')
        require(sha256(original)==protocol['parent_bundle_sha256'] and sha256(parent/'report.json')==protocol['parent_report_sha256'],'E_FROZEN','Parent changed')
        verify_files(lock['files']);start=time.monotonic();report.update(status='running',queue_wait_seconds=start-wait,recovery_started_utc=datetime.now(timezone.utc).isoformat());save()
        workspace=out/'runtime-workspace';workspace.mkdir();os.environ['BIOPACK_JOB_ROOT']=str(workspace/'jobs');os.environ['BIOPACK_CONSOLE_JOB_ID']='historical-sif-recovery-04'
        method=out/'package/methods/baron_rna_reprocessing';method.mkdir(parents=True);(out/'package/model').mkdir()
        shutil.copyfile(parent/'package/classification.json',out/'package/classification.json')
        shutil.copyfile(parent/'package/state.json',out/'parent-state.json');shutil.copyfile(parent/'package/model/usage.json',out/'parent-model-usage.json')
        write_json(out/'package/model/usage.json',{'calls':[],'cost':None,'scope':'No new model call; parent usage retained separately'})
        for name in ['interface.json','software-inventory.json','execution-plan.json','input-preflight.json','export.json']:
            shutil.copyfile(original.parent/name,method/name)
        shutil.copytree(original.parent/'assets',method/'assets')
        archive=original.parent/'image.docker.tar';require(sha256(archive)==protocol['oci_sha256'],'E_CHECKSUM','OCI changed');os.link(archive,method/'image.docker.tar')
        # Compare both already executed Docker results before consuming new SIF work.
        for i,(request,reference) in enumerate(zip(lock['requests'],lock['independent_references'])):
            rows=[r for r in old['runs'] if r.get('stage')=='docker_analysis' and r['request']==request and r['status']=='passed'];require(len(rows)==1,'E_ACCEPTANCE','One accepted generated result per input required')
            report['runs'].append(rows[0]);comparison=compare(Path(rows[0]['output']),Path(reference),Path(request));write_json(out/f'docker-{i}.comparison.json',comparison)
            report['runs'].append(dict(stage='docker_fidelity',dataset=i,**comparison));save()
        for n,tmp in enumerate(protocol['temporary_filesystem_mb']):
            work=out/f'conversion-{n}';work.mkdir();os.link(archive,work/'image.docker.tar');name='biopack-historical-sif-recovery-04-'+str(n)
            command=['docker','run','--name',name,'--network','none','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges',
                '--cpus','2','--memory','20480m','--memory-swap','20480m','--mount',f'type=bind,source={work},target=/artifacts','--tmpfs',f'/tmp:rw,exec,size={tmp}m',
                '-e','APPTAINER_TMPDIR=/tmp','-e','APPTAINER_CACHEDIR=/tmp/cache','-e','HOME=/tmp',protocol['converter'],'build','--disable-cache','/artifacts/image.sif','docker-archive:///artifacts/image.docker.tar']
            tick=time.monotonic()
            try:
                result=process.run(command,stdout=process.PIPE,stderr=process.STDOUT,timeout=1800);(work/'transport-output.bin').write_bytes(result.stdout)
                logs=process.run(['docker','logs',name],stdout=process.PIPE,stderr=process.STDOUT,timeout=30);(work/'container.log').write_bytes(logs.stdout)
                inspected=process.check_output(['docker','inspect',name],timeout=30);(work/'container-inspect.json').write_bytes(inspected)
                state=json.loads(inspected)[0]['State'];ok=result.returncode==0 and state['ExitCode']==0 and (work/'image.sif').is_file()
                entry=dict(status='passed' if ok else 'failed',returncode=result.returncode,container_exit=state['ExitCode'],oom_killed=state['OOMKilled'],tmpfs_mb=tmp,elapsed_seconds=time.monotonic()-tick,log=str(work/'container.log'),log_sha256=sha256(work/'container.log'))
                report['conversions'].append(entry);save()
                if ok:
                    os.link(work/'image.sif',method/'image.sif');bundle['artifacts']['sif']=dict(status='passed',path='image.sif',sha256=sha256(method/'image.sif'),size_bytes=(method/'image.sif').stat().st_size,converter=protocol['converter'],elapsed_seconds=entry['elapsed_seconds'],temporary_filesystem_mb=tmp,execution={'apptainer':'not_run','singularity':'not_run'});break
                message=logs.stdout.decode('utf8',errors='replace').lower()
                require(n==0 and any(s in message for s in ['no space left','not enough space','filesystem full']),'E_SIF_CONVERSION','Conversion failed without an authorized space-only retry; inspect retained container log')
            finally:
                process.run(['docker','rm','--force',name],capture_output=True,timeout=30)
        require((method/'image.sif').is_file(),'E_SIF_CONVERSION','No accepted native SIF')
        with interface_scope(read_json(selection/'interfaces.json')):
            for i,(request,reference) in enumerate(zip(lock['requests'],lock['independent_references'])):
                target=out/f'singularity-{i}';tick=time.monotonic()
                result=run(bundle['tool']['tool_id'],Path(request),target,'singularity',image=str(method/'image.sif'),tool_record=bundle['tool'],asset_root=method/'assets',runtime_helper='sha256:b6cfd29a50841ab4d0cf93cf1e1aede560a07262ebdb1ae0c333e25aaa967ae1')
                report['runs'].append(dict(stage='singularity_helper',dataset=i,status=result['status'],elapsed_seconds=time.monotonic()-tick,output=str(target)));save();require(result['status']=='passed','E_ANALYSIS','SIF execution failed')
                comparison=compare(target,Path(reference),Path(request));write_json(out/f'singularity-{i}.comparison.json',comparison);report['runs'].append(dict(stage='singularity_fidelity',dataset=i,**comparison));save()
        verify_files(lock['files']);require(sha256(original)==protocol['parent_bundle_sha256'],'E_FROZEN','Parent bundle changed')
        bundle['validation'].update(singularity='passed',scientific_fidelity='passed',standalone_launcher='not_run');bundle['recovery']={'parent_failed_attempt':str(parent),'protocol_sha256':sha256(out/'recovery-protocol.json'),'adapter_unchanged':True,'new_model_calls':0}
        write_json(method/'bundle.json',bundle);write_json(out/'package/state.json',dict(status='passed_development_recovery',parent_state='../parent-state.json',capabilities={bundle['tool']['tool_id']:{'status':'passed','delivery_status':'passed','attempts':[]}}))
        report.update(status='passed_selected_paper_route',bundle=str(method/'bundle.json'),bundle_sha256=sha256(method/'bundle.json'),complete_real_inputs=2,recovery_elapsed_seconds=time.monotonic()-start)
    except Exception as exc:report.update(status='failed',code=getattr(exc,'code','E_RECOVERY'),error=str(exc))
    finally:
        report.update(ended_utc=datetime.now(timezone.utc).isoformat(),elapsed_seconds=time.monotonic()-start if start is not None else None);save()
    print(report['status'],report.get('error',''),flush=True)


if __name__=='__main__':
    with process.runtime_session():main()
