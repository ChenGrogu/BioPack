"""Freeze complete real inputs and run native feasibility before selecting trials."""
from datetime import datetime,timezone
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.validation import validate_inputs
from evaluation.bounded_native_container_v3 import run as bounded_run


def main():
    base=ROOT/'artifacts/gpb-core-completion-20261129'
    environment=base/'glmgampoi-native-environment-03/report.json';env=read_json(environment)
    require(env['status']=='built_native_environment_not_analysis','E_PREREQUISITE','Wait for measured native environment')
    out=base/'glmgampoi-native-qualification-01';out.mkdir(exist_ok=False)
    code=out/'code';code.mkdir()
    for name in ('glmgampoi_native_qualification.py','glmgampoi_native_qualification.R'):
        shutil.copyfile(ROOT/'evaluation'/name,code/name)
    data=[];files={str(p):sha256(p) for p in code.iterdir()}
    for p in [Path(__file__),ROOT/'evaluation/bounded_native_container_v3.py',ROOT/'evaluation/bounded_native_container.py']:
        files[str(p)]=sha256(p)
    for name in ('bottomly_21_mice','mammary_luminal_6'):
        source=Path('D:/BioPack/formal-study-20261125/bulk-data-05')/name/'request.json'
        request=read_json(source);validate_inputs(request,source.parent)
        folder=out/'inputs'/name;folder.mkdir(parents=True)
        shutil.copyfile(source,folder/'request.json')
        for d in request['inputs'].values():
            relative=Path(d['path']);require(not relative.is_absolute() and '..' not in relative.parts,'E_PATH','Expected portable source input')
            p=folder/relative;p.parent.mkdir(parents=True,exist_ok=True)
            require(sha256(source.parent/relative)==d['sha256'],'E_CHECKSUM','Full original input changed')
            shutil.copyfile(source.parent/relative,p);require(sha256(p)==d['sha256'],'E_CHECKSUM','Input copy differs');files[str(p)]=sha256(p)
        files[str(folder/'request.json')]=sha256(source)
        data.append(dict(dataset=name,request=str(folder/'request.json'),source_request=str(source),request_sha256=sha256(source)))
    image_id=process.check_output(['docker','image','inspect',env['image_id'],'--format','{{.Id}}'],text=True,timeout=30).strip()
    require(image_id.startswith('sha256:') and len(image_id)==71,'E_IMAGE','Actual immutable image identity required')
    plan=dict(created_utc=datetime.now(timezone.utc).isoformat(),image_id=image_id,build_iid=env['image_id'],environment_sha256=sha256(environment),
        data=data,files=files,native_parameters=dict(size_factors='ratio',max_lfc='Inf',overdispersion_shrinkage=True,ridge_penalty=0,subsample=False,on_disk=False),
        cpu=2,memory_mb=4096,timeout_seconds_each=1800,network=False,native_audit_tolerance=1e-10,
        selection_status='qualification_not_formal_trial',whole_input=True,source_version='1.18.0',
        generated_adapter_exists=False,generator_access_to_reference=False,primary_results_changed=False)
    write_json(out/'plan.json',plan)
    report=dict(status='running',plan_sha256=sha256(out/'plan.json'),runs=[],adapter_written=False,formal_onboarding='not_run')
    save=lambda:write_json(out/'report.json',report)
    save()
    with process.runtime_session():
        require(not process.check_output(['docker','ps','-q'],text=True,timeout=30).strip(),'E_ACTIVE_JOB','Serial scientific execution required')
        for data in plan['data']:
            output=out/'runs'/data['dataset'];output.mkdir(parents=True);request=Path(data['request'])
            row=dict(dataset=data['dataset'],status='running',request_sha256=data['request_sha256']);report['runs'].append(row);save();start=time.monotonic()
            command=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL',
                '--security-opt','no-new-privileges','--cpus','2','--memory','4096m','--pids-limit','256',
                '--tmpfs','/tmp:rw,size=256m','-e','HOME=/tmp','-e','TMPDIR=/tmp','-e','OMP_NUM_THREADS=2','-e','OPENBLAS_NUM_THREADS=2']
            for source,target,ro in [(request.parent,'/inputs',True),(code,'/reference',True),(output,'/outputs',False)]:
                command+=['--mount',f'type=bind,source={source},target={target}'+(',readonly' if ro else '')]
            command+=['--entrypoint','python',plan['image_id'],'/reference/glmgampoi_native_qualification.py','/inputs/request.json','/outputs']
            row['command']=command
            try:
                for p,h in files.items():require(sha256(p)==h,'E_FROZEN','Qualification file changed')
                with (output/'runtime.log').open('w',encoding='utf8') as log:
                    result=bounded_run(command,log,1800,row,checkpoint=save)
                row['returncode']=result.returncode;require(result.returncode==0,'E_NATIVE','Native call failed; retain log')
                receipt=read_json(output/'receipt.json');require(receipt['status']=='passed_native_qualification','E_NATIVE','Missing native receipt')
                require(receipt['request_sha256']==data['request_sha256'] and sha256(output/'native-result.tsv')==receipt['result_sha256'],'E_CHECKSUM','Native binding differs')
                row.update(status='passed',receipt=receipt,receipt_sha256=sha256(output/'receipt.json'))
            except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_NATIVE'),error=str(exc))
            row['elapsed_seconds']=time.monotonic()-start;save();print(data['dataset'],row['status'],flush=True)
    report.update(status='passed_native_feasibility' if all(r['status']=='passed' for r in report['runs']) else 'failed_native_feasibility',ended_utc=datetime.now(timezone.utc).isoformat())
    save()


if __name__=='__main__':main()
