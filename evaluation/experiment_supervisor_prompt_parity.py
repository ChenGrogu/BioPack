"""Hard whole-attempt wall guard, including model, builds, analysis and SIF.

No recurring automation. The foreground supervisor owns one worker and its
uniquely labelled containers. Timeout cleanup never targets unrelated jobs.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,require,sha256
from biopack.study import verify_files


def owned_containers(tag):
    ids=process.check_output(['docker','ps','-q','--filter','label=biopack.console.job='+tag],text=True,timeout=30).split()
    result=[]
    for cid in ids:
        info=json.loads(process.check_output(['docker','inspect',cid],text=True,timeout=30))[0]
        require(info['Config'].get('Labels',{}).get('biopack.console.job')==tag,'E_ID','Container ownership label mismatch')
        result.append(info['Id'])
    return result


def stop_owned(tag):
    removed=[]
    for cid in owned_containers(tag):
        process.run(['docker','rm','--force',cid],check=True,timeout=30);removed.append(cid)
    return removed


def supervise(lock,case,arm,out):
    lock=Path(lock).resolve();out=Path(out).resolve();doc=read_json(lock);verify_files(doc['files'])
    require(not out.exists(),'E_OUTPUT_EXISTS','A recorded attempt cannot be overwritten')
    parent=out.parent;parent.mkdir(parents=True,exist_ok=True)
    receipt=parent/(out.name+'.supervisor.json');require(not receipt.exists(),'E_OUTPUT_EXISTS','Supervisor record already exists')
    tag='experiment-'+uuid.uuid4().hex;env={**os.environ,'BIOPACK_CONSOLE_JOB_ID':tag}
    command=[sys.executable,'-X','utf8',str(ROOT/'evaluation/experiment_onboarding_prompt_parity.py'),'--lock',str(lock),'--case',case,'--arm',arm,'--output',str(out)]
    record=dict(status='running',command=command,label=tag,lock_sha256=sha256(lock),supervisor_sha256=sha256(__file__),timeout_seconds=doc['budgets']['max_wall_seconds'],cleanup=[],model_process_group_cleanup=None)
    write_json(receipt,record);start=time.monotonic()
    with (parent/(out.name+'.stdout.log')).open('w',encoding='utf8') as log,(parent/(out.name+'.stderr.log')).open('w',encoding='utf8') as err:
        kwargs={'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {'start_new_session':True}
        p=subprocess.Popen(command,stdout=log,stderr=err,env=env,cwd=ROOT,**kwargs)
        try:
            p.wait(timeout=doc['budgets']['max_wall_seconds']);record.update(status='worker_finished',returncode=p.returncode)
        except (subprocess.TimeoutExpired,KeyboardInterrupt) as exc:
            record.update(status='timed_out' if isinstance(exc,subprocess.TimeoutExpired) else 'cancelled')
            # Only this worker's process tree, never another Codex session.
            if os.name=='nt':
                killed=subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'],capture_output=True,text=True)
                record['model_process_group_cleanup']={'returncode':killed.returncode,'stderr':killed.stderr}
            else:
                import signal
                os.killpg(p.pid,signal.SIGKILL);record['model_process_group_cleanup']='owned process group SIGKILL'
            p.wait(timeout=30)
        finally:
            try:record['cleanup']=stop_owned(tag)
            except Exception as exc:record['cleanup_error']=str(exc)
            record['elapsed_seconds']=time.monotonic()-start;write_json(receipt,record)
    return record


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--lock',required=True);p.add_argument('--case',required=True);p.add_argument('--arm',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    print(json.dumps(supervise(a.lock,a.case,a.arm,a.output),indent=2),flush=True)
