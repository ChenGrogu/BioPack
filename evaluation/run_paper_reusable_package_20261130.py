"""A separately frozen development replay on two legal real-data cohorts."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,importlib,sys,os,time,subprocess,uuid
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc13'
sys.path.insert(0,str(CORE));sys.path.insert(1,str(ROOT));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.study import verify_files


def worker(a,out):
    case=ROOT/f'artifacts/gpb-capability-execution-20261130/{a.case}-paper-selection-{a.selection}';lock=read_json(case/'lock.json');verify_files(lock['files'])
    work=out/'runtime-workspace';work.mkdir(exist_ok=False)
    os.environ['BIOPACK_JOB_ROOT']=str(work/'jobs');os.environ['BIOPACK_BUNDLE_REGISTRY']=str(out/'empty-bundles.json');os.environ['BIOPACK_ENVIRONMENT_REGISTRY']=str(out/'environments.sqlite3')
    write_json(out/'empty-bundles.json',{'tools':[]})
    report=dict(status='running',started_utc=datetime.now(timezone.utc).isoformat(),selection_sha256=sha256(case/'lock.json'),
        source_to_delivery_seconds=None,runs=[],manual_adapter_edits=[],automatic_unseen_claim=False,
        scope='Selected original paper route plus a complete additional biological cohort from same study; not whole-paper reproduction or independent studies',monetary_cost=None)
    save=lambda:write_json(out/'report.json',report);save();start=time.monotonic();queue_start=start
    try:
        while any(not Path(p).exists() or read_json(p).get('status') in ('running','queued') for p in a.wait_report):
            require(time.monotonic()-queue_start<18000,'E_QUEUE_TIMEOUT','Prior bounded experiment still active')
            report.update(queue_wait_seconds=time.monotonic()-queue_start);save();time.sleep(20)
        report.update(queue_wait_seconds=time.monotonic()-queue_start,source_submission_utc=datetime.now(timezone.utc).isoformat());save();start=time.monotonic()
        from biopack.packaging import controller
        from evaluation.budget_model import ExperimentModel
        from biopack.interfaces.registry import interface_scope
        from biopack.execution import run
        compare=importlib.import_module('evaluation.gpb_'+a.case+'_paper_compare').compare
        controller.Model=ExperimentModel;original=controller.run
        def timed_run(*args,**kwargs):
            tick=time.monotonic();row=dict(stage='docker_analysis',request=str(args[1]),output=str(args[2]),status='running')
            try:value=original(*args,**kwargs);row['status']=value['status'];return value
            except Exception as exc:row.update(status='failed',error=str(exc));raise
            finally:row['elapsed_seconds']=time.monotonic()-tick;report['runs'].append(row);save()
        controller.run=timed_run
        controller.package(case/'sources.yaml',out/'package',config_file=case/'config.yaml')
        bundles=list((out/'package/methods').glob('*/bundle.json'))
        if not bundles:
            state=read_json(out/'package/state.json');failure=state.get('error',{})
            require(False,failure.get('code','E_DELIVERY'),failure.get('message','No completed workflow bundle; inspect classification and attempts'))
        require(len(bundles)==1,'E_DELIVERY','One complete workflow bundle required')
        bp=bundles[0];bundle=read_json(bp)
        require(bundle['validation']['docker']=='passed' and bundle['artifacts']['sif']['status']=='passed','E_DELIVERY','Incomplete Docker/SIF')
        state=read_json(out/'package/state.json');cap=state['capabilities'][bundle['tool']['tool_id']];attempt=next(x for x in reversed(cap['attempts']) if x.get('status')=='passed')
        require(len(attempt['tests'])==len(lock['requests'])==2,'E_ACCEPTANCE','Both complete real inputs required')
        with interface_scope(read_json(case/'interfaces.json')):
            for i,(request,reference) in enumerate(zip(lock['requests'],lock['independent_references'])):
                request=Path(request);reference=Path(reference)
                require(attempt['tests'][i]['request_sha256']==sha256(request),'E_FROZEN','Unexpected test request/order')
                docker=out/'package'/attempt['tests'][i]['output'];comparison=compare(docker,reference,request)
                write_json(out/f'docker-{i}.comparison.json',comparison)
                if i==0:write_json(out/'docker.comparison.json',comparison)
                report['runs'].append(dict(stage='docker_fidelity',dataset=i,**comparison));save()
                target=out/f'singularity-{i}';tick=time.monotonic()
                result=run(bundle['tool']['tool_id'],request,target,'singularity',image=str(bp.parent/'image.sif'),tool_record=bundle['tool'],asset_root=bp.parent/'assets',runtime_helper='sha256:b6cfd29a50841ab4d0cf93cf1e1aede560a07262ebdb1ae0c333e25aaa967ae1')
                report['runs'].append(dict(stage='singularity_helper',dataset=i,status=result['status'],elapsed_seconds=time.monotonic()-tick,output=str(target)));save()
                require(result['status']=='passed','E_ANALYSIS','SIF analysis failed')
                comparison=compare(target,reference,request);write_json(out/f'singularity-{i}.comparison.json',comparison)
                if i==0:write_json(out/'singularity.comparison.json',comparison)
                report['runs'].append(dict(stage='singularity_fidelity',dataset=i,**comparison));save()
        verify_files(lock['files']);report.update(status='passed_selected_paper_route',bundle=str(bp),bundle_sha256=sha256(bp),source_to_delivery_seconds=time.monotonic()-start,complete_real_inputs=2)
    except Exception as exc:report.update(status='failed',code=getattr(exc,'code','E_EXPERIMENT'),error=str(exc))
    finally:report.update(elapsed_seconds=time.monotonic()-start,ended_utc=datetime.now(timezone.utc).isoformat());save()
    print(report['status'],report.get('error',''),flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--case',choices=['recent','historical'],required=True);p.add_argument('--attempt',required=True);p.add_argument('--selection',required=True);p.add_argument('--wait-report',action='append',default=[]);p.add_argument('--worker',action='store_true');a=p.parse_args()
    out=Path(f'D:/BioPack/gpb-capability-study-20261130/{a.case}-paper-attempt-{a.attempt}')
    if a.worker:worker(a,out);return
    out.mkdir(exist_ok=False);tag=a.case+'-paper-'+uuid.uuid4().hex
    record=dict(status='running',worker_sha256=sha256(__file__),label=tag,max_wall_seconds=28800);write_json(out/'supervisor.json',record)
    argv=[sys.executable,'-X','utf8',str(Path(__file__).resolve()),'--case',a.case,'--attempt',a.attempt,'--selection',a.selection,'--worker']
    for prior in a.wait_report:argv+=['--wait-report',prior]
    with process.runtime_session(),(out/'stdout.log').open('wb') as log,(out/'stderr.log').open('wb') as err:
        child=subprocess.Popen(argv,cwd=ROOT,env={**os.environ,'BIOPACK_CONSOLE_JOB_ID':tag},stdout=log,stderr=err,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:child.wait(timeout=28800);record.update(status='worker_finished',returncode=child.returncode)
        except (subprocess.TimeoutExpired,KeyboardInterrupt):subprocess.run(['taskkill','/PID',str(child.pid),'/T','/F'],capture_output=True);record['status']='interrupted_or_timeout'
        finally:
            ids=process.check_output(['docker','ps','-q','--filter','label=biopack.console.job='+tag],text=True,stderr=process.DEVNULL,timeout=45).split()
            for cid in ids:process.run(['docker','rm','-f',cid],capture_output=True,timeout=45)
            record['owned_containers_cleaned']=ids;write_json(out/'supervisor.json',record)
            if not (out/'report.json').exists():write_json(out/'report.json',dict(status='failed',code='E_PREFLIGHT',scientific_execution='not_run',error='See stderr.log and supervisor.json'))
    print(record,flush=True)


if __name__=='__main__':main()
