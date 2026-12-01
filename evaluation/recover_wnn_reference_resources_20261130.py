"""Explicit recovery only for a terminal default future memory-guard failure.

No adapter or image change, no new LLM call, no scientific parameter or comparator
change. Earlier passed runs are reused with their original receipts; the failed
parent remains failed. Additional native fitting is counted in its own protocol.
"""
from pathlib import Path
from datetime import datetime,timezone
import json,os,sys,time,shutil
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc14'
sys.path.insert(0,str(CORE));sys.path.insert(1,str(ROOT));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.study import verify_files
from biopack.execution import run
from biopack.interfaces.registry import interface_scope
from evaluation.gpb_capability_wnn_compare import compare


def main():
    base=Path('D:/BioPack/gpb-capability-study-20261130');art=ROOT/'artifacts/gpb-capability-execution-20261130'
    parent=base/'wnn-attempt-03';old=read_json(parent/'report.json')
    require(old['status']=='failed' and old.get('code')=='E_REFERENCE','E_ACCEPTANCE','Terminal parent reference failure required')
    failed=[r for r in old['runs'] if r.get('stage')=='original_method' and r.get('dataset')==1 and r.get('returncode')!=0]
    require(len(failed)==1 and 'future.globals.maxSize' in Path(failed[0]['log']).read_text(encoding='utf8',errors='replace'),
        'E_ACCEPTANCE','Recovery applies only to the observed default future export-size guard')
    native_path=base/'wnn-resource-native-02/report.json';native=read_json(native_path)
    require(native['status']=='passed_native_resource_execution','E_ACCEPTANCE','Separately declared native run not complete')
    selection=art/'wnn-selection-03';lock=read_json(selection/'lock.json');verify_files(lock['files'])
    original=parent/'package/methods/paired_rna_atac_wnn/bundle.json';bundle=read_json(original)
    require(bundle['image_id']==native['image_id'],'E_IMAGE','Native environment differs')
    require(bundle['artifacts']['sif']['status']=='passed' and bundle['validation']['docker']=='passed','E_ACCEPTANCE','Qualified Docker and actual SIF required')
    reference=Path(native['output'])
    for name,expected in native['outputs'].items():require(sha256(reference/name)==expected,'E_FROZEN','Native output changed')
    for stage in ('docker_fidelity','singularity_fidelity'):
        require(any(r.get('stage')==stage and r.get('dataset')==0 and r.get('status')=='passed' for r in old['runs']),
            'E_ACCEPTANCE','First input must already have passed the original comparison')
    out=base/'wnn-attempt-04';out.mkdir(exist_ok=False)
    protocol=dict(driver_sha256=sha256(__file__),selection_lock_sha256=sha256(selection/'lock.json'),parent_report_sha256=sha256(parent/'report.json'),
        parent_bundle_sha256=sha256(original),additional_native_report=str(native_path),additional_native_report_sha256=sha256(native_path),
        image_id=bundle['image_id'],additional_environment=native['environment'],
        comparator_sha256=sha256(ROOT/'evaluation/gpb_capability_wnn_compare.py'),new_model_calls=0,new_native_fits=0,new_images=0,manual_adapter_edits=[],
        reused_native_fits=2,scope='Independent resource qualification plus remaining SIF execution; no autonomous source-to-delivery success',
        wait_reports=[str(art/'featurecounts-example-delivery-01/report.json')])
    write_json(out/'recovery-protocol.json',protocol)
    report=dict(status='queued',attempt_type='development_resource_recovery',family='wnn',version=lock['version'],started_utc=datetime.now(timezone.utc).isoformat(),
        selection_lock_sha256=protocol['selection_lock_sha256'],recovery_protocol_sha256=sha256(out/'recovery-protocol.json'),
        parent_failed_attempt=str(parent/'report.json'),parent_report_sha256=protocol['parent_report_sha256'],additional_native_qualification=str(native_path),
        source_to_validated_delivery_seconds=None,runs=[],phases=[],manual_adapter_edits=[],new_model_calls=0,new_native_fits=0,new_images=0,
        automatic_unseen_method_claim=False,monetary_cost=None,runtime_scope=old['runtime_scope'])
    save=lambda:write_json(out/'report.json',report);save();queued=time.monotonic();start=None
    try:
        while any(not Path(p).exists() or read_json(p).get('status') in ('running','queued') for p in protocol['wait_reports']):
            require(time.monotonic()-queued<18000,'E_QUEUE_TIMEOUT','Prior standalone job remains active');time.sleep(20)
        require(sha256(__file__)==protocol['driver_sha256'],'E_FROZEN','Recovery driver changed')
        require(sha256(parent/'report.json')==protocol['parent_report_sha256'] and sha256(original)==protocol['parent_bundle_sha256'],'E_FROZEN','Parent evidence changed')
        require(sha256(native_path)==protocol['additional_native_report_sha256'],'E_FROZEN','Native qualification changed')
        start=time.monotonic();report.update(status='running',queue_wait_seconds=start-queued,recovery_started_utc=datetime.now(timezone.utc).isoformat());save()
        workspace=out/'runtime-workspace';workspace.mkdir();os.environ['BIOPACK_JOB_ROOT']=str(workspace/'jobs');os.environ['BIOPACK_CONSOLE_JOB_ID']='wnn-resource-recovery-04'
        method=out/'package/methods/paired_rna_atac_wnn';method.mkdir(parents=True);(out/'package/model').mkdir()
        for name in ('interface.json','execution-plan.json','software-inventory.json','input-preflight.json','export.json'):
            if (original.parent/name).is_file():shutil.copyfile(original.parent/name,method/name)
        shutil.copytree(original.parent/'assets',method/'assets')
        shutil.copyfile(parent/'package/classification.json',out/'package/classification.json')
        shutil.copyfile(parent/'package/state.json',out/'parent-state.json')
        shutil.copyfile(parent/'package/model/usage.json',out/'parent-model-usage.json')
        write_json(out/'package/model/usage.json',dict(calls=[],cost=None,scope='No new model call; parent usage retained separately'))
        for kind in ('docker_archive','sif'):
            item=bundle['artifacts'][kind];src=original.parent/item['path'];require(sha256(src)==item['sha256'],'E_CHECKSUM','Image changed')
            os.link(src,method/Path(item['path']).name);item['path']=Path(item['path']).name
        for i,request in enumerate(lock['requests']):
            rows=[r for r in old['runs'] if r.get('stage')=='docker_analysis' and r.get('request')==request and r.get('status')=='passed']
            require(rows,'E_ACCEPTANCE','Accepted Docker output missing');report['runs'].append(dict(rows[-1],reused_from=str(parent/'report.json')))
        for stage in ('original_method','docker_fidelity','singularity_helper','singularity_fidelity'):
            rows=[r for r in old['runs'] if r.get('stage')==stage and r.get('dataset')==0]
            require(len(rows)==1,'E_ACCEPTANCE','Expected one first-input receipt');report['runs'].append(dict(rows[0],reused_from=str(parent/'report.json')))
        for name in ('docker-0.comparison.json','singularity-0.comparison.json'):shutil.copyfile(parent/name,out/name)
        report['runs'].append(dict(stage='original_method',dataset=1,status='passed',returncode=0,output=str(reference),elapsed_seconds=native['elapsed_seconds'],
            reused_from=str(native_path),resource_option=native['environment'],timing_scope='Separate original-method call; not newly executed by this recovery'))
        docker=Path(report['runs'][1]['output']);comparison=compare(docker,reference,lock['requests'][1]);write_json(out/'docker-1.comparison.json',comparison)
        report['runs'].append(dict(stage='docker_fidelity',dataset=1,**comparison));save()
        with interface_scope(read_json(selection/'interfaces.json')):
            target=out/'singularity-1';tick=time.monotonic()
            result=run(bundle['tool']['tool_id'],Path(lock['requests'][1]),target,'singularity',image=str(method/'image.sif'),tool_record=bundle['tool'],asset_root=method/'assets',runtime_helper='sha256:b6cfd29a50841ab4d0cf93cf1e1aede560a07262ebdb1ae0c333e25aaa967ae1')
            report['runs'].append(dict(stage='singularity_helper',dataset=1,status=result['status'],elapsed_seconds=time.monotonic()-tick,output=str(target)));save()
            require(result['status']=='passed','E_ANALYSIS','SIF execution failed')
            comparison=compare(target,reference,lock['requests'][1]);write_json(out/'singularity-1.comparison.json',comparison)
            report['runs'].append(dict(stage='singularity_fidelity',dataset=1,**comparison));save()
        verify_files(lock['files']);require(sha256(original)==protocol['parent_bundle_sha256'],'E_FROZEN','Parent bundle changed')
        bundle['validation'].update(scientific_fidelity='passed',docker='passed',singularity='passed',apptainer='not_run',standalone_launcher='not_run')
        bundle['recovery']=dict(parent_failed_attempt=str(parent),protocol_sha256=sha256(out/'recovery-protocol.json'),adapter_unchanged=True,new_model_calls=0)
        write_json(method/'bundle.json',bundle)
        write_json(out/'package/state.json',dict(status='passed_development_resource_recovery',parent_state='../parent-state.json',capabilities={bundle['tool']['tool_id']:dict(status='passed',delivery_status='passed',attempts=[])}))
        report.update(status='passed_complete_workflow',bundle=str(method/'bundle.json'),bundle_sha256=sha256(method/'bundle.json'),complete_real_inputs=2,recovery_elapsed_seconds=time.monotonic()-start)
    except Exception as exc:report.update(status='failed',code=getattr(exc,'code','E_RECOVERY'),error=str(exc))
    finally:report.update(ended_utc=datetime.now(timezone.utc).isoformat(),elapsed_seconds=time.monotonic()-start if start is not None else None);save()
    print(report['status'],report.get('error',''),flush=True)


if __name__=='__main__':
    with process.runtime_session():main()
