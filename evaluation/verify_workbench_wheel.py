"""Build and independently install the current workbench development wheel."""
import os
import subprocess
import sys
import shutil
from pathlib import Path
from datetime import datetime,timezone
from biopack.common import ROOT,write_json,sha256
from biopack import __version__

def main():
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);parser.add_argument('--environment',required=True)
    parser.add_argument('--uv',default=shutil.which('uv') or str(ROOT/'.bootstrap/uv.exe'))
    args=parser.parse_args();out=Path(args.output).resolve();out.mkdir(parents=True,exist_ok=False)
    envdir=Path(args.environment).resolve();assert not envdir.exists()
    report={'status':'running','started':datetime.now(timezone.utc).isoformat(),'commands':[],'scientific_analysis':False}
    env={**os.environ,'UV_CACHE_DIR':os.environ.get('UV_CACHE_DIR',str(ROOT/'.runtime/workbench-uv-cache')),'UV_LINK_MODE':'copy'}
    uv=args.uv
    def run(stage,command,cwd=ROOT,variables=env):
        with (out/(stage+'.log')).open('wb') as log:r=subprocess.run([str(x) for x in command],cwd=cwd,env=variables,stdout=log,stderr=subprocess.STDOUT,timeout=900)
        report['commands'].append({'stage':stage,'returncode':r.returncode,'log_sha256':sha256(out/(stage+'.log'))});write_json(out/'report.json',report)
        if r.returncode:raise RuntimeError(stage+' failed; see retained log')
    try:
        constraints=out/'build-constraints.txt';constraints.write_text('setuptools==80.9.0\n')
        run('build',[uv,'build','--wheel','--build-constraint',constraints,'--out-dir',out/'dist',ROOT])
        wheel=next((out/'dist').glob('*.whl'))
        run('venv',[uv,'venv','--python',sys.executable,envdir])
        python=envdir/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
        run('install',[uv,'pip','install','--python',python,str(wheel)+'[web,agent,mcp]'])
        variables=dict(env)
        for key in ('BIOPACK_ROOT','BIOPACK_INTERFACES_FILE','PYTHONPATH'):variables.pop(key,None)
        variables.update(BIOPACK_BUNDLE_REGISTRY=str(out/'empty-bundles.json'),BIOPACK_ENVIRONMENT_REGISTRY=str(out/'empty-environments.sqlite3'),BIOPACK_RUNTIME_CONFIG=str(out/'no-runtime.json'))
        code='''
import json,sys
from pathlib import Path
import biopack
from biopack.common import ROOT
from biopack.integrity import check
from biopack.web.app import create_app
from fastapi.testclient import TestClient
assert biopack.__version__==__EXPECTED_VERSION__
assert Path(biopack.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
assert ROOT.is_relative_to(Path(sys.prefix).resolve())
app=create_app(Path.cwd()/'independent-state',token='independent-install-test',start_worker=False)
with TestClient(app,headers={'Authorization':'Bearer independent-install-test'}) as c:
 p=c.post('/api/projects',json={'title':'Installed wheel'}).json()['id']
 s=c.post('/api/projects/'+p+'/sessions',json={'title':'Persisted session'}).json()['id']
 assert c.get('/workbench.html').status_code==200
 assert c.get('/workbench.js').status_code==200
 assert c.get('/').status_code==200
 for endpoint in ('/api/catalog','/api/advisor/catalog','/api/interfaces/defaults','/api/methods','/api/bundles','/api/jobs'):
  assert c.get(endpoint).status_code==200,endpoint
 assert c.get('/api/projects/'+p+'/sessions/'+s+'/context').json()['project']['id']==p
 assert len(c.get('/api/workbench/tools').json())==17
from biopack.workbench.store import ProjectStore
from biopack.web.store import Store
assert ProjectStore(Store(Path.cwd()/'independent-state')).session(p,s)['id']==s
import biopack.mcp_server
print(json.dumps({'status':'passed','version':biopack.__version__,'catalog':check(),'installed_module':biopack.__file__,'persistent_project':p,'mcp_import':'passed','web_assets':'passed'}))
'''.replace('__EXPECTED_VERSION__',repr(__version__))
        run('independent-check',[python,'-I','-X','utf8','-c',code],out,variables)
        report.update(status='passed',wheel=str(wheel),wheel_sha256=sha256(wheel),independent_environment=str(envdir),result=__import__('json').loads((out/'independent-check.log').read_text(encoding='utf8')))
    except Exception as exc:report.update(status='failed',error=str(exc))
    report['finished']=datetime.now(timezone.utc).isoformat();write_json(out/'report.json',report);print(report['status'])
    return 0 if report['status']=='passed' else 1

if __name__=='__main__':sys.exit(main())
