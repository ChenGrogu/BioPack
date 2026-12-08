"""Exercise the real packaged local service. No scientific success is claimed."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.request

parser=argparse.ArgumentParser();parser.add_argument('--data-dir',required=True);parser.add_argument('--output',required=True)
args=parser.parse_args();root=Path(args.data_dir).resolve();root.mkdir(parents=True,exist_ok=True)
checks=[]
def record(name,**details):
    checks.append({'name':name,'status':'passed',**details})
    Path(args.output).write_text(json.dumps(checks,indent=2),encoding='utf-8')
def call(route,body=None,authenticated=True):
    c=json.loads((root/'connection.json').read_text())
    headers={'Content-Type':'application/json'}
    if authenticated:headers['Authorization']='Bearer '+c['token']
    req=urllib.request.Request(c['url']+route,data=None if body is None else json.dumps(body).encode(),headers=headers)
    try:
        with urllib.request.urlopen(req,timeout=10) as response:return response.status,json.load(response)
    except urllib.error.HTTPError as exc:return exc.code,json.load(exc)
def start():
    log=(root/'service.log').open('ab')
    p=subprocess.Popen([sys.executable,'-m','biopack.desktop_service','--data-dir',str(root)],stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    log.close()
    deadline=time.monotonic()+45
    while time.monotonic()<deadline:
        try:
            code,row=call('/api/desktop/status')
            if code==200 and row['queue_alive']:return p,row
        except (OSError,ValueError):pass
        time.sleep(.2)
    raise RuntimeError('Service startup timed out')
p=None
try:
    p,status=start();record('real_service_boot',version=status['version'])
    assert call('/api/desktop/status',authenticated=False)[0]==401
    assert call('/api/desktop/stop',{},False)[0]==401
    record('desktop_routes_require_authentication')
    second=subprocess.run([sys.executable,'-m','biopack.desktop_service','--data-dir',str(root)],capture_output=True,text=True,timeout=20)
    assert second.returncode!=0 and call('/api/desktop/status')[1]['pid']==status['pid']
    record('duplicate_service_start_rejected')
    code,project=call('/api/projects',{'title':'Service persistence check'});assert code in (200,201)
    from biopack.web.store import Store
    store=Store(root/'state')
    fixture=store.create({'test_only':'desktop shutdown guard; no scientific execution'})
    assert call('/api/desktop/stop',{})[0]==409
    record('stop_refuses_preparing_job',fixture_kind='controller-state fault injection')
    code,_=call('/api/jobs/'+fixture['id']+'/cancel',{});assert code==200,code
    assert store.get(fixture['id'])['status']=='cancelled'
    record('cancel_keeps_job_record')
    assert call('/api/desktop/stop',{})[0]==200;p.wait(timeout=20)
    record('explicit_idle_stop')
    p,status=start()
    assert any(x['id']==project['id'] for x in call('/api/projects')[1])
    assert store.get(fixture['id'])['status']=='cancelled'
    record('restart_retains_projects_and_cancelled_attempt_without_resubmit')
    assert call('/api/desktop/stop',{})[0]==200;p.wait(timeout=20)
except Exception as exc:
    checks.append({'name':'exception','status':'failed','error':repr(exc)})
    Path(args.output).write_text(json.dumps(checks,indent=2),encoding='utf-8');raise
finally:
    if p and p.poll() is None:p.terminate();p.wait(timeout=15)
