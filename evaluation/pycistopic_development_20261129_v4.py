"""A separately frozen development attempt, gated on two complete native fits.

The old prerequisite-blocked formal rows and their budgets remain unchanged.
No adapter is provided here; the existing model worker generates it after freeze.
"""
import argparse
import copy
from datetime import datetime,timezone
import os
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.study import verify_files
from evaluation.experiment_freeze import freeze
from evaluation.experiment_supervisor_recovery import supervise
from evaluation.experiment_judge import judge
from evaluation.formal_serial_recovery_v3 import idle
from evaluation.formal_heldout_prepare import GOALS,CONTRACTS
from evaluation.bounded_native_container_v3 import run as native_run

STUDY=Path('D:/BioPack/formal-study-20261125')
CURRENT=ROOT/'artifacts/native-followup-20261128'
PREVIOUS=ROOT/'artifacts/training-recovery-20261127'
OLD=ROOT/'artifacts/formal-recovery-20261126'


def transport_probe(lock,selection,output):
    """Verify actual E-to-D binds before spending model or fitting budget."""
    image=lock['cases'][0]['base_image_id']
    checked=process.run(['docker','image','inspect',image,'--format','{{.Id}}'],capture_output=True,text=True,timeout=30)
    require(checked.returncode==0 and checked.stdout.strip()==image,'E_IMAGE','Pinned development base is unavailable')
    source=selection/'transport-input';source.mkdir(exist_ok=False)
    target=output/'transport-probe';target.mkdir(exist_ok=False)
    payload=source/'payload.bin';payload.write_bytes(bytes(range(256))*64);expected=sha256(payload)
    code='from pathlib import Path;import hashlib;d=Path("/input/payload.bin").read_bytes();assert hashlib.sha256(d).hexdigest()=="'+expected+'";Path("/probe/copied.bin").write_bytes(d)'
    cmd=['docker','run','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL',
        '--security-opt','no-new-privileges','--cpus','1','--memory','128m',
        '--mount',f'type=bind,source={source},target=/input,readonly',
        '--mount',f'type=bind,source={target},target=/probe',
        '--entrypoint','/opt/reference-env/bin/python',image,'-c',code]
    record=dict(status='running',fixture='16 KiB transport checksum, not biological data or a method test',new_scientific_fits=0)
    def save():write_json(target/'report.json',record)
    try:
        with process.runtime_session(),(target/'runtime.log').open('w',encoding='utf8') as log:
            result=native_run(cmd,log,30,record,checkpoint=save)
        require(result.returncode==0 and sha256(target/'copied.bin')==expected,'E_HOST_STORAGE','Active-source/delivery bind probe failed')
        record.update(status='passed',payload_sha256=expected)
    except Exception as exc:
        record.update(status='failed',code=getattr(exc,'code','E_RUNTIME_HOST'),error=str(exc));raise
    finally:save()
    return dict(status='passed',report=str(target/'report.json'),sha256=sha256(target/'report.json'))


def amended_request(source,destination):
    """Declared resource-only amendment; full input and scientific settings stay fixed."""
    source,destination=Path(source),Path(destination);original=read_json(source);request=copy.deepcopy(original)
    require(original['execution']==dict(seed=17,cpus=4,memory_mb=24576,timeout_seconds=3600,network=False),
        'E_RESOURCE','Unexpected original native resource request')
    destination.mkdir(parents=True,exist_ok=False);copies=[]
    for role,desc in request['inputs'].items():
        src=source.parent/Path(desc['path'].replace('\\','/')).name
        require(sha256(src)==desc['sha256'],'E_CHECKSUM','Native source input changed')
        target=destination/(role+src.suffix);shutil.copyfile(src,target)
        require(sha256(target)==desc['sha256'],'E_CHECKSUM','Development input differs')
        desc['path']=target.name;copies.append(dict(role=role,source=str(src),path=str(target),sha256=desc['sha256']))
    request['execution'].update(cpus=2,timeout_seconds=7200)
    restored=copy.deepcopy(request);restored['execution']=original['execution']
    for role,desc in original['inputs'].items():restored['inputs'][role]['path']=desc['path']
    require(restored==original,'E_SEMANTICS','Resource amendment changed scientific fields')
    write_json(destination/'request.json',request)
    receipt=dict(source_request=str(source),source_sha256=sha256(source),request_sha256=sha256(destination/'request.json'),
        before=original['execution'],after=request['execution'],inputs=copies,scientific_fields_changed=False,
        reason='New development budget prospectively declared after complete native feasibility; no old request edited')
    write_json(destination/'resource-amendment.json',receipt)
    return destination/'request.json'


def verify_native_history(files):
    """Historical source is verified against its preserved snapshot, not rewritten."""
    snapshot=ROOT/'artifacts/native-followup-20261128/frozen-source-snapshot-01'
    index=read_json(snapshot/'index.json')['files']
    archived={row['original_path']:row for row in index.values()}
    for path,expected in files.items():
        if sha256(path)==expected:continue
        # Only controller evolution is allowed here. Scientific inputs, original
        # scripts, schemas and outputs must still match their historical bytes.
        require(Path(path).is_relative_to(ROOT/'biopack'),'E_FROZEN','Historical non-controller file changed: '+path)
        row=archived.get(path)
        require(row and row['sha256']==expected and sha256(snapshot/row['archive_path'])==expected,
            'E_FROZEN','Historical controller snapshot missing or changed: '+path)


def prepare(selection):
    probe=read_json('D:/BioPack/native-environment-probe-20261129-02/report.json')
    require(probe['status']=='passed_environment_transport','E_PREREQUISITE','Docker and native SIF interpreter probes must pass first')
    wheel=ROOT/'artifacts/native-inventory-fix-20261129/controller-wheel-083-01'
    require(read_json(wheel/'report.json')['status']=='passed_build_and_independent_install','E_PREREQUISITE','Independent wheel installation required')
    for name,expected in read_json(wheel/'source-manifest.json')['files'].items():
        if Path(name).parts[0]=='biopack':require(sha256(ROOT/name)==expected,'E_FROZEN','Controller changed after installed-wheel verification: '+name)
    series=CURRENT/'series-01';report=read_json(series/'report.json')
    require(report['status']=='terminal_check_individual_stage_results','E_PREREQUISITE','Wait for the terminal native queue')
    second=next(r for r in report['stages'] if r['id']=='pycistopic_second')
    require(second['status']=='completed_second_input_native_fit' and second['output_audit']['status']=='passed_native_output_audit',
        'E_PREREQUISITE','Second native input has not passed its output audit')
    first=PREVIOUS/'pycistopic-low-overhead-05';audit=PREVIOUS/'pycistopic-completion-audit-01.json'
    require(read_json(first/'report.json')['status']=='native_fit_completed_not_packaging_acceptance'
        and read_json(audit)['status']=='passed_native_output_audit','E_PREREQUISITE','First native input audit required')
    verify_native_history(read_json(series/'protocol.json')['files']);verify_files(second['output_files'])
    verify_files(read_json(audit)['files'])
    selection=Path(selection).resolve();selection.mkdir(parents=True,exist_ok=False)
    calibration=read_json(STUDY/'experiment-calibration-selection-04/manifest.json')
    bounded=read_json(STUDY/'bounded-sif-calibration-01/report.json')
    inventory=read_json(STUDY/'heldout-environment-inventory-01/report.json')
    scratch=next(r for r in read_json(STUDY/'native-scratch-environments-01/report.json')['runs'] if r['family']=='pycistopic')
    inv=next(r for r in inventory['runs'] if r['family']=='pycistopic')
    require(inventory['status']==bounded['status']==scratch['status']=='passed'
        and scratch['parent_image_id']==inv['image_id'],'E_ENVIRONMENT','Measured warm base/scratch proof required')
    resources={key:Path(value['path']).read_text(encoding='utf8') for key,value in inv['inventories'].items()}
    reference_files={str(p):sha256(p) for p in [series/'report.json',series/'protocol.json',audit,first/'report.json',
        first/'protocol.json',Path(__file__),ROOT/'evaluation/experiment_supervisor_recovery.py',
        ROOT/'evaluation/experiment_onboarding_recovery.py',ROOT/'evaluation/formal_heldout_prepare.py',
        ROOT/'evaluation/bounded_native_container_v3.py',ROOT/'evaluation/bounded_native_container.py',ROOT/'evaluation/native_container.py',
        STUDY/'heldout-environment-inventory-01/report.json',STUDY/'native-scratch-environments-01/report.json',
        STUDY/'bounded-sif-calibration-01/report.json']}
    for item in inv['inventories'].values():
        require(sha256(item['path'])==item['sha256'],'E_CHECKSUM','Environment inventory changed')
        reference_files[item['path']]=item['sha256']
    original=read_json(OLD/'pycistopic-original-references-06/report.json')['runs']
    requests=[];references=[]
    for i,native in enumerate((first/'output',Path(second['output']))):
        source=Path(original[i]['output'])/'inputs/atac_request.json'
        receipt=read_json(native/'receipt.json')
        require(sha256(source)==receipt['request_sha256'] and sha256(native/'reference.tsv')==receipt['reference_sha256'],
            'E_REFERENCE','Complete native reference binding changed')
        request=amended_request(source,selection/'data'/str(i+1));requests.append(str(request))
        files={**reference_files,**{str(native/n):sha256(native/n) for n in ('reference.tsv','receipt.json','native-parameters.tsv')},
            str(request.parent/'resource-amendment.json'):sha256(request.parent/'resource-amendment.json')}
        references.append(dict(path=str(native),files=files,
            reuse='Same source, data and scientific parameters. Original receipt/request unchanged; new request reflects the already tested 2 CPU/7200 s limits.'))
    goal=GOALS['pycistopic']+'\nUse this exact public interface: '+CONTRACTS['pycistopic']+'. '+\
        'The base declares a writable Linux /tmp volume for Ray sockets; /work is separate. '+\
        'Keep the native memory guard. Ray may use object_store_memory=1073741824 and _temp_dir="/tmp/ray". '+\
        'For the native subprocess set OMP_NUM_THREADS=1 and OPENBLAS_NUM_THREADS=1, matching the independently tested one-worker native configuration within the two-CPU limit. '+\
        'The requests explicitly allow 7200 seconds each; do not reduce data or the 150 native iterations. '+\
        'Measured reusable native environment follows; it is not a hidden reference answer.\n'+__import__('json').dumps(resources)
    case=dict(id='pycistopic',family='pycistopic',contract_id=CONTRACTS['pycistopic'],goal=goal,
        native_python_executable='/opt/reference-env/bin/python',
        interface_config=dict(version='1.0.0',mode='defaults',contracts=[],preferred_contracts=[CONTRACTS['pycistopic']]),
        runtime_job_root=str(selection/'runtime-jobs'),
        source_report=str(STUDY/'source-build-refresh-03/pycistopic/resolved/sources.json'),
        base_image_id=scratch['image_id'],native_parent_image_id=inv['image_id'],base_inventory=resources,
        target=dict(os='linux',architecture='amd64',device='cpu',offline=True,python_environment='inherited'),
        requests=requests,references=references,
        comparator=dict(kind='module',entrypoint='pycistopic_compare:compare',files=[str(ROOT/'evaluation/pycistopic_compare.py')]),
        version_checks=[dict(argv=['/opt/reference-env/bin/python','-I','-c',"import importlib.metadata as m;print(m.version('pycisTopic'))"],expected='2.0a0')])
    budgets=copy.deepcopy(calibration['budgets']);budgets['max_wall_seconds']=36000
    manifest=dict(stage='development_pycistopic_native_inventory_v4_not_primary',arms=['full'],cases=[case],
        budgets=budgets,model=calibration['model'],sif_builder_image=bounded['builder_image_id'],singularity_helper=calibration['singularity_helper'],
        primary_results_changed=False,heldout=False,manual_adapter_edits=False,source_exposure='Native source and feasibility already examined during development',
        development_changes=['Check generated native inventory against measured metadata before build; read controller-owned inventory instead of copying versions',
            'Native interpreter dependency ownership and public execution-context handoff; prior source snapshots retained',
            'Use existing preferred_contracts setting for the explicitly requested interface; source-only discovery defaults remain unchanged',
            'Pass the selected E-drive runtime job root into the worker and input-receipt cleanup; do not inherit an operator directory'],
        resource_amendment='Explicit 2 CPU/24 GiB/7200 s requests, whole attempt 36000 s; model/call/token/repair/build budgets retained',
        reference_policy='Reuse two immutable native fits; retain their original request/resource receipts. No tolerance or reference data edited.',
        storage_policy='Verified per-run input copies can be released after container exit; original data, requests and all attempt evidence retained.',
        runtime_scope='Docker and native SingularityCE in the existing non-root offline Linux helper; direct HPC not_run',
        human_reference_status='not_run_waiting_real_operators',independent_curator_status='pending_real_reviewer',
        created_utc=datetime.now(timezone.utc).isoformat())
    write_json(selection/'manifest.json',manifest);print(freeze(selection/'manifest.json',selection/'lock.json'),flush=True)


def execute(selection,output):
    selection=Path(selection).resolve();output=Path(output).resolve();lock=read_json(selection/'lock.json')
    verify_files(lock['files']);idle()
    require(shutil.disk_usage('C:/').free>5*1024**3 and shutil.disk_usage(ROOT).free>12*1024**3
        and shutil.disk_usage(output.parent).free>20*1024**3,'E_HOST_STORAGE','Maintain native and delivery storage reserves')
    output.mkdir(parents=True,exist_ok=False);record=dict(status='running',started_utc=datetime.now(timezone.utc).isoformat(),
        lock=str(selection/'lock.json'),lock_sha256=sha256(selection/'lock.json'),heldout=False,primary_results_changed=False,
        manual_adapter_edits=False,human_control_measurements=0)
    write_json(output/'report.json',record);start=time.monotonic();attempt=output/'pycistopic__full_development'
    previous_job_root=os.environ.get('BIOPACK_JOB_ROOT')
    os.environ['BIOPACK_JOB_ROOT']=str(selection/'runtime-jobs')
    try:
        record['transport_preflight']=transport_probe(lock,selection,output)
        write_json(output/'report.json',record);idle()
        with process.runtime_session():
            supervision=supervise(selection/'lock.json','pycistopic','full',attempt)
            verdict=output/(attempt.name+'.external-judge.json')
            result=judge(selection/'lock.json','pycistopic',attempt,verdict)
        record.update(status='completed_development_attempt',verdict=result['status'],fidelity=result['fidelity'],
            budget_compliant=result['budget_compliant'],supervision=supervision['status'],external_judge=str(verdict),external_judge_sha256=sha256(verdict))
    except Exception as exc:record.update(status='failed_or_interrupted',code=getattr(exc,'code','E_DEVELOPMENT'),error=str(exc))
    finally:
        if previous_job_root is None:os.environ.pop('BIOPACK_JOB_ROOT',None)
        else:os.environ['BIOPACK_JOB_ROOT']=previous_job_root
    record.update(elapsed_seconds=time.monotonic()-start,ended_utc=datetime.now(timezone.utc).isoformat())
    write_json(output/'report.json',record);print(record['status'],flush=True)
    return record


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['prepare','run']);parser.add_argument('--selection',required=True)
    parser.add_argument('--output');args=parser.parse_args()
    if args.action=='prepare':prepare(args.selection)
    else:
        if not args.output:parser.error('--output required for run')
        result=execute(args.selection,args.output)
        sys.exit(0 if result.get('verdict')=='passed' else 1)
