"""Independent candidate wheel build and install, outside the source checkout."""
from pathlib import Path
import os,sys,json,subprocess,time,hashlib
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'artifacts/gpb-capability-execution-20261130/rc16-install-check-02'
CORE=Path('D:/BioPack/gpb-capability-study-20261130/engineering-0.8.4rc16')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
    OUT.mkdir(exist_ok=False)
    report=dict(previous_failed_install=str(ROOT/'artifacts/gpb-capability-execution-20261130/rc16-release-check-01/independent-install.json'),recovery_reason='D-drive venv interpreter could not execute (Windows access denied); reuse identical built wheel in a clean C-drive environment',status='running',steps=[],production_unchanged='0.8.3',scientific_analysis=False)
    dest=OUT/'independent-install.json';assert not dest.exists()
    def save():dest.write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    def call(name,args,cwd=OUT,env=None):
        log=OUT/(name+'.log');assert not log.exists();start=time.monotonic()
        with log.open('wb') as f:p=subprocess.run(list(map(str,args)),cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=900)
        report['steps'].append(dict(name=name,returncode=p.returncode,elapsed_seconds=time.monotonic()-start,log_sha256=sha(log)));save()
        assert p.returncode==0,name
    save()
    try:
        uv=ROOT/'.bootstrap/uv.exe'
        wheel=next((ROOT/'artifacts/gpb-capability-execution-20261130/rc16-release-check-01/dist').glob('*.whl'))
        report['reused_wheel_sha256']=sha(wheel);save()
        target=Path.home()/'.biopack/install-checks/rc16-20261130';assert not target.exists()
        call('venv',[uv,'venv','--python',sys.executable,target])
        py=target/'Scripts/python.exe'
        call('install',[uv,'pip','install','--python',py,str(wheel)+'[web,agent,mcp]'])
        outside=Path('D:/BioPack/gpb-capability-study-20261130/rc16-install-outside-02');outside.mkdir(exist_ok=False)
        env=os.environ.copy()
        for key in ('BIOPACK_ROOT','BIOPACK_INTERFACES_FILE','PYTHONPATH'):env.pop(key,None)
        env.update(BIOPACK_BUNDLE_REGISTRY=str(outside/'empty-bundles.json'),BIOPACK_ENVIRONMENT_REGISTRY=str(outside/'empty-environments.sqlite3'),BIOPACK_RUNTIME_CONFIG=str(outside/'absent-runtime.json'))
        call('installed_catalog',[py,'-I','-X','utf8','-m','biopack','catalog','check'],outside,env)
        check='''
import biopack,json,sys,tempfile
from pathlib import Path
from biopack.common import ROOT
from biopack.packaging.source_spans import r_definition_spans
from biopack.catalog_examples import verify
assert biopack.__version__=='0.8.4rc16'
assert Path(biopack.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
assert ROOT.is_relative_to(Path(sys.prefix).resolve())
assert r_definition_spans('junk <- function(x) {x}\\n'+'# long\\n'*3000+'Target.Seurat <- function(x) {x}\\n',{'Target'})==[(3001,3002)]
examples=verify();assert examples['status']=='passed'
print(json.dumps(dict(status='passed',version=biopack.__version__,module=biopack.__file__,examples=examples)))
'''
        call('installed_version_examples',[py,'-I','-X','utf8','-c',check],outside,env)
        report.update(status='passed',wheel=str(wheel),wheel_sha256=sha(wheel),installed_environment=str(target))
    except Exception as exc:report.update(status='failed',error=str(exc))
    save();print(report['status'],flush=True)
if __name__=='__main__':main()
