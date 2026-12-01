"""Freeze two complete real annotation inputs, then run the original entrypoints."""
from datetime import datetime, timezone
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.validation import validate_inputs
from evaluation.bounded_native_container_v3 import run as bounded_run


def main():
    base=ROOT/'artifacts/gpb-prospective-20261129'
    environment=base/'pyscn-native-environment-02/report.json'; env=read_json(environment)
    require(env['status']=='built_native_environment_not_analysis','E_PREREQUISITE','Wait for actual build')
    out=base/'pyscn-native-qualification-01';out.mkdir(exist_ok=False)
    code=out/'code';code.mkdir();script=code/'pyscn_native_qualification.py'
    shutil.copyfile(ROOT/'evaluation/pyscn_native_qualification.py',script)
    files={str(p):sha256(p) for p in [script,Path(__file__),ROOT/'evaluation/bounded_native_container_v3.py',ROOT/'evaluation/bounded_native_container.py']}
    data=[]
    for name in ('muraro_all_donors','segerstolpe_all_donors'):
        source=Path('D:/BioPack/formal-study-20261125/annotation-data-02/method-inputs')/name/'request.json'
        request=read_json(source); _,loaded=validate_inputs(request,source.parent); del loaded
        folder=out/'inputs'/name;folder.mkdir(parents=True)
        shutil.copyfile(source,folder/'request.json')
        for d in request['inputs'].values():
            relative=Path(d['path']);require(not relative.is_absolute() and '..' not in relative.parts,'E_PATH','Portable source required')
            require(sha256(source.parent/relative)==d['sha256'],'E_CHECKSUM','Original input changed')
            shutil.copyfile(source.parent/relative,folder/relative);files[str(folder/relative)]=d['sha256']
        files[str(folder/'request.json')]=sha256(source)
        data.append(dict(dataset=name,request=str(folder/'request.json'),request_sha256=sha256(source),source=str(source)))
    plan=dict(created_utc=datetime.now(timezone.utc).isoformat(),files=files,data=data,image_id=env['image_id'],
        environment_sha256=sha256(environment),source_commit=env['commit'],software_version=env['measured_version'],
        resource_policy='Use unchanged request 4 CPU/12288 MiB/3600s; algorithm and BLAS threads fixed to 1',
        preprocessing='reference-only seurat HVG2000; no additional cell/input feature filtering or logarithm',
        native_parameters=dict(n_trees=1000,n_top_genes=30,n_top_gene_pairs=40,n_rand=None,n_comps=50,build_graph=False,random_state=17),
        qualification_not_formal_trial=True,adapter_written=False)
    write_json(out/'plan.json',plan)
    report=dict(status='running',plan_sha256=sha256(out/'plan.json'),runs=[],automatic_onboarding='not_run')
    save=lambda:write_json(out/'report.json',report);save()
    with process.runtime_session():
        require(not process.check_output(['docker','ps','-q'],text=True,timeout=30).strip(),'E_ACTIVE_JOB','Serial execution only')
        for item in data:
            request=Path(item['request']);output=out/'runs'/item['dataset'];output.mkdir(parents=True)
            row=dict(dataset=item['dataset'],status='running',request_sha256=item['request_sha256']);report['runs'].append(row);save();tick=time.monotonic()
            cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL',
                '--security-opt','no-new-privileges','--cpus','4','--memory','12288m','--pids-limit','256','--tmpfs','/tmp:rw,size=512m',
                '-e','HOME=/tmp','-e','TMPDIR=/tmp','-e','MPLCONFIGDIR=/tmp/mpl','-e','NUMBA_CACHE_DIR=/tmp/numba','-e','NUMBA_NUM_THREADS=1',
                '-e','OMP_NUM_THREADS=1','-e','OPENBLAS_NUM_THREADS=1','-e','MKL_NUM_THREADS=1','-e','PYTHONHASHSEED=17']
            for src,dst,ro in [(request.parent,'/inputs',True),(code,'/reference',True),(output,'/outputs',False)]:
                cmd+=['--mount',f'type=bind,source={src},target={dst}'+(',readonly' if ro else '')]
            cmd+=['--entrypoint','python',env['image_id'],'/reference/pyscn_native_qualification.py','/inputs/request.json','/outputs']
            row['command']=cmd
            try:
                for path,digest in files.items():require(sha256(path)==digest,'E_FROZEN','Qualification input/code changed')
                with (output/'runtime.log').open('w',encoding='utf8') as log:result=bounded_run(cmd,log,3600,row,checkpoint=save)
                require(result.returncode==0,'E_NATIVE','Original call failed; retain log')
                receipt=read_json(output/'receipt.json');require(receipt['status']=='passed_native_qualification','E_NATIVE','Missing native receipt')
                require(receipt['request_sha256']==item['request_sha256'] and sha256(output/'reference.tsv')==receipt['reference_sha256'],'E_CHECKSUM','Native binding differs')
                row.update(status='passed',receipt=receipt,receipt_sha256=sha256(output/'receipt.json'))
            except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_NATIVE'),error=str(exc))
            row['elapsed_seconds']=time.monotonic()-tick;save();print(item['dataset'],row['status'],flush=True)
    report.update(status='passed_native_feasibility' if all(r['status']=='passed' for r in report['runs']) else 'failed_native_feasibility',ended_utc=datetime.now(timezone.utc).isoformat());save()


if __name__=='__main__':main()
