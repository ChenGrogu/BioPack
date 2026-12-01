"""Bounded source-to-Docker/SIF attempt, independently compared on both full inputs."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,json,sys,os,time,subprocess,uuid,shutil,importlib
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc10'
sys.path.insert(0,str(CORE));sys.path.insert(1,str(ROOT));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.study import verify_files

def wait_previous(paths,out):
    start=time.monotonic()
    while True:
        pending=[]
        for p in paths:
            if not p.exists() or read_json(p).get('status') in ('running','queued'):pending.append(str(p))
        if not pending:break
        require(time.monotonic()-start<18000,'E_QUEUE_TIMEOUT','Earlier bounded job still active')
        write_json(out/'queue.json',dict(status='waiting',prior_reports=pending,elapsed_seconds=time.monotonic()-start))
        time.sleep(20)
    elapsed=time.monotonic()-start;write_json(out/'queue.json',dict(status='released',elapsed_seconds=elapsed));return elapsed

def command(argv,log,timeout):
    start=time.monotonic()
    with log.open('wb') as f:r=process.run(argv,stdout=f,stderr=process.STDOUT,timeout=timeout)
    return dict(returncode=r.returncode,elapsed_seconds=time.monotonic()-start,log=str(log),log_sha256=sha256(log))

def worker(kind,out,prior):
    case=ROOT/f'artifacts/gpb-capability-execution-20261130/{kind}-selection-03';lock=read_json(case/'lock.json');verify_files(lock['files'])
    workspace=out/'runtime-workspace';workspace.mkdir(parents=True,exist_ok=False)
    os.environ['BIOPACK_JOB_ROOT']=str(workspace/'jobs');os.environ['BIOPACK_BUNDLE_REGISTRY']=str(out/'empty-bundles.json');os.environ['BIOPACK_ENVIRONMENT_REGISTRY']=str(out/'environments.sqlite3')
    write_json(out/'empty-bundles.json',{'tools':[]})
    report=dict(status='running',family=kind,version=lock['version'],selection_lock_sha256=sha256(case/'lock.json'),started_utc=datetime.now(timezone.utc).isoformat(),phases=[],runs=[],manual_adapter_edits=[],monetary_cost=None,automatic_unseen_method_claim=False,runtime_scope='Docker and native SingularityCE in nonroot offline helper; direct HPC and Apptainer not_run')
    save=lambda:write_json(out/'report.json',report);save();start=time.monotonic();wait_seconds=0.
    compare=importlib.import_module(f'evaluation.gpb_capability_{kind}_compare').compare
    try:
        # Queue time precedes source submission and does not consume the fixed
        # model budget. The wall-clock and queue durations remain separately saved.
        wait_seconds=wait_previous(prior,out)
        report['queue_wait_seconds']=wait_seconds;save()
        from biopack.packaging import controller
        from evaluation.budget_model import ExperimentModel
        controller.Model=ExperimentModel
        original_run=controller.run
        def timed_run(*args,**kwargs):
            nonlocal wait_seconds
            require(shutil.disk_usage(out).free>30*1024**3,'E_STORAGE','Insufficient D staging reserve')
            tick=time.monotonic();row=dict(stage='docker_analysis',request=str(args[1]),output=str(args[2]),status='running')
            try:
                value=original_run(*args,**kwargs);row['status']=value['status'];return value
            except Exception as exc:row.update(status='failed',error=str(exc));raise
            finally:row['elapsed_seconds']=time.monotonic()-tick;report['runs'].append(row);save()
        controller.run=timed_run
        report['source_submitted_utc']=datetime.now(timezone.utc).isoformat();save()
        packaging=time.monotonic();result=controller.package(case/'sources.yaml',out/'package',config_file=case/'config.yaml')
        report['phases'].append(dict(stage='packaging_through_docker_and_export',wall_seconds=time.monotonic()-packaging,queue_wait_seconds=wait_seconds));report['package_status']=result.get('status');save()
        bundles=list((out/'package/methods').glob('*/bundle.json'));require(len(bundles)==1,'E_DELIVERY','One complete mainstream method bundle required')
        bp=bundles[0];b=read_json(bp);method=bp.parent
        require(b['validation']['docker']=='passed' and b['artifacts']['sif']['status']=='passed','E_DELIVERY','Docker/SIF incomplete')
        state=read_json(out/'package/state.json');cap=state['capabilities'][b['tool']['tool_id']];attempt=next(r for r in reversed(cap['attempts']) if r.get('status')=='passed')
        from biopack.execution import run
        from biopack.interfaces.registry import interface_scope
        with interface_scope(read_json(case/'interfaces.json')):
            for i,path in enumerate(lock['requests']):
                req=read_json(path);ref=workspace/f'original-{i}';ref.mkdir()
                argv=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges','--cpus',str(req['execution']['cpus']),'--memory',str(req['execution']['memory_mb'])+'m','--memory-swap',str(req['execution']['memory_mb'])+'m','--tmpfs','/tmp:rw,size=1024m','--label','biopack.console.job='+os.environ['BIOPACK_CONSOLE_JOB_ID']]
                mounts=[(path,'/inputs/request.json'),(ROOT/f'evaluation/gpb_capability_{kind}_reference.py','/reference.py')]
                if kind=='wnn':mounts.append((ROOT/'evaluation/gpb_capability_wnn_reference.R','/reference.R'))
                targets={'alignment':'alignment.bam','genome_sizes':'genome.sizes','rna':'rna.h5ad','atac':'atac.h5ad','pairs':'pairs.tsv'}
                for role,d in req['inputs'].items():mounts.append((d['path'],'/inputs/'+targets[role]))
                for src,dst in mounts:argv+=['--mount',f'type=bind,source={src},target={dst},readonly']
                argv+=['--mount',f'type=bind,source={ref},target=/outputs','-e','HOME=/tmp','-e','TMPDIR=/outputs','-e','OMP_NUM_THREADS=1','-e','OPENBLAS_NUM_THREADS=1','-e','MKL_NUM_THREADS=1','-e','NUMBA_NUM_THREADS=1','--entrypoint','/opt/deeptools/bin/python' if kind=='deeptools' else '/usr/local/bin/python',b['image_id'],'/reference.py','--request','/inputs/request.json','--output','/outputs']
                native=command(argv,out/f'original-{i}.log',req['execution']['timeout_seconds']+180);report['runs'].append(dict(stage='original_method',dataset=i,output=str(ref),**native));save();require(native['returncode']==0,'E_REFERENCE','Original call failed')
                docker=out/'package'/attempt['tests'][i]['output'];comparison=compare(docker,ref,path);write_json(out/f'docker-{i}.comparison.json',comparison);report['runs'].append(dict(stage='docker_fidelity',dataset=i,**comparison));save()
                target=out/f'singularity-{i}';tick=time.monotonic()
                sif=run(b['tool']['tool_id'],path,target,'singularity',image=str(method/'image.sif'),tool_record=b['tool'],asset_root=method/'assets',runtime_helper='sha256:b6cfd29a50841ab4d0cf93cf1e1aede560a07262ebdb1ae0c333e25aaa967ae1')
                report['runs'].append(dict(stage='singularity_helper',dataset=i,status=sif['status'],elapsed_seconds=time.monotonic()-tick,output=str(target)));save();require(sif['status']=='passed','E_ANALYSIS','SIF analysis failed')
                comparison=compare(target,ref,path);write_json(out/f'singularity-{i}.comparison.json',comparison);report['runs'].append(dict(stage='singularity_fidelity',dataset=i,**comparison));save()
        verify_files(lock['files']);report.update(status='passed_complete_workflow',bundle=str(bp),bundle_sha256=sha256(bp),source_to_validated_delivery_seconds=time.monotonic()-packaging)
    except Exception as exc:report.update(status='failed',code=getattr(exc,'code','E_EXPERIMENT'),error=str(exc))
    finally:
        report.update(ended_utc=datetime.now(timezone.utc).isoformat(),total_elapsed_seconds=time.monotonic()-start,queue_wait_seconds=wait_seconds);save()
    print(report['status'],report.get('error',''),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('--method',choices=['wnn','deeptools'],required=True);p.add_argument('--output',required=True);p.add_argument('--wait-report',action='append',default=[]);p.add_argument('--worker',action='store_true');a=p.parse_args();out=Path(a.output).resolve();prior=list(map(Path,a.wait_report))
    if a.worker:worker(a.method,out,prior);return
    require(not out.exists(),'E_OUTPUT_EXISTS','Preserve prior attempt');out.mkdir(parents=True)
    tag=a.method+'-'+uuid.uuid4().hex;record=dict(status='running',label=tag,max_wall_seconds=28800,worker_sha256=sha256(__file__));write_json(out/'supervisor.json',record)
    argv=[sys.executable,'-X','utf8',str(Path(__file__).resolve()),'--method',a.method,'--output',str(out),'--worker']
    for path in prior:argv+=['--wait-report',str(path)]
    with process.runtime_session(),(out/'stdout.log').open('wb') as log,(out/'stderr.log').open('wb') as err:
        child=subprocess.Popen(argv,stdout=log,stderr=err,cwd=ROOT,env={**os.environ,'BIOPACK_CONSOLE_JOB_ID':tag},creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:child.wait(timeout=28800);record.update(status='worker_finished',returncode=child.returncode)
        except (subprocess.TimeoutExpired,KeyboardInterrupt):subprocess.run(['taskkill','/PID',str(child.pid),'/T','/F'],capture_output=True);record['status']='interrupted_or_timeout'
        finally:
            ids=process.check_output(['docker','ps','-q','--filter','label=biopack.console.job='+tag],text=True,timeout=45).split()
            for cid in ids:process.run(['docker','rm','--force',cid],check=True,timeout=45)
            record['owned_containers_cleaned']=ids;write_json(out/'supervisor.json',record)
            if not (out/'report.json').exists():
                write_json(out/'report.json',dict(status='failed',code='E_PREFLIGHT',scientific_execution='not_run',error='Worker ended before analysis report; inspect stderr.log and supervisor.json',supervisor=record))
    print(record,flush=True)

if __name__=='__main__':main()
