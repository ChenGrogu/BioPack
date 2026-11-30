"""Build an isolated 0.8.3 wheel and install into a fresh, independent environment."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from biopack.common import sha256,write_json,require


def main(attempt=1):
    out=ROOT/f'artifacts/native-inventory-fix-20261129/controller-wheel-083-{attempt:02d}'
    out.mkdir(exist_ok=False);source=out/'source';source.mkdir()
    report=dict(status='running',started_utc=datetime.now(timezone.utc).isoformat(),commands=[],scientific_analysis=False)
    def save():write_json(out/'report.json',report)
    save()
    try:
        for name in ('biopack','task_specs','data_types','taxonomy','tools','interfaces','agent','extensions','examples','docs','runtimes'):
            shutil.copytree(ROOT/name,source/name,ignore=shutil.ignore_patterns('__pycache__','*.pyc','_resources'))
        for name in ('pyproject.toml','setup.py','README.md','requirements.lock'):
            shutil.copyfile(ROOT/name,source/name)
        write_json(out/'source-manifest.json',{'files':{str(p.relative_to(source)):sha256(p) for p in source.rglob('*') if p.is_file()}})
        uv=ROOT/'.bootstrap/uv.exe'
        constraints=out/'build-constraints.txt';constraints.write_text('setuptools==80.9.0\n',encoding='utf8')
        def call(name,args,cwd=out,env=None):
            with (out/(name+'.log')).open('wb') as log:
                result=subprocess.run([str(x) for x in args],cwd=cwd,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=900)
            report['commands'].append(dict(stage=name,returncode=result.returncode,log_sha256=sha256(out/(name+'.log'))));save()
            require(result.returncode==0,'E_INSTALL',name+' failed; original log retained')
        call('build',[uv,'build','--wheel','--build-constraint',constraints,'--out-dir',out/'dist',source])
        wheel=next((out/'dist').glob('*.whl'))
        target=ROOT/f'.runtime/wheel-verification-083-{attempt:02d}'
        require(not target.exists(),'E_OUTPUT_EXISTS','Fresh environment required')
        call('venv',[uv,'venv','--python',sys.executable,target])
        installed=target/'Scripts/python.exe'
        call('install',[uv,'pip','install','--python',installed,str(wheel)+'[web,agent,mcp]'])
        outside=Path(f'D:/BioPack/formal-study-20261125/wheel-check-083-{attempt:02d}');outside.mkdir(exist_ok=False)
        env=os.environ.copy()
        for key in ('BIOPACK_ROOT','BIOPACK_INTERFACES_FILE','PYTHONPATH'):env.pop(key,None)
        env.update(BIOPACK_BUNDLE_REGISTRY=str(outside/'empty-bundles.json'),BIOPACK_ENVIRONMENT_REGISTRY=str(outside/'empty-environments.sqlite3'),BIOPACK_RUNTIME_CONFIG=str(outside/'no-runtime.json'))
        check=r'''
import json,sys
from pathlib import Path
import biopack
from biopack.common import ROOT
from biopack.integrity import check
from biopack.packaging.r_versions import r_versions_equal
from biopack import runtime_evidence
from biopack.web.app import create_app
assert biopack.__version__=='0.8.3'
assert Path(biopack.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
assert ROOT.is_relative_to(Path(sys.prefix).resolve())
result=check();assert result['profiles']==91 and result['validated_profiles']==0
from biopack.packaging.native_python import public_context,protocol
assert 'api_key' not in public_context('test',{'api_key':'private','os':'linux'})['target']
assert 'execution' in protocol()['properties']
from biopack.packaging.native_python import verify_inventory_files
from biopack.common import BioPackError
try:
 verify_inventory_files({'supporting_files':[{'path':'helpers/inventory.json','content':json.dumps({'python':'3.11.18','packages':{'numpy':'2.2.6'}})}]}, {'python':'3.11.18','packages':{'numpy':'1.26.4'}})
except BioPackError as exc: assert exc.code=='E_ENVIRONMENT_METADATA'
else: raise AssertionError('Wrong native metadata accepted by installed package')
assert r_versions_equal('1.6-5','1.6.5') and not r_versions_equal('4.3.0.1','4.3.0')
app=create_app(Path.cwd()/'console',start_worker=False)
print(json.dumps({'status':'passed','version':biopack.__version__,'catalog':result,'root':str(ROOT),'isolated_flag':sys.flags.isolated,'web_app_created':bool(app)}))
'''
        call('independent-check',[installed,'-I','-X','utf8','-c',check],outside,env)
        report.update(status='passed_build_and_independent_install',wheel=str(wheel),wheel_sha256=sha256(wheel),
            source_manifest_sha256=sha256(out/'source-manifest.json'),independent_environment=str(target),
            isolated_python_flag=True,working_directory_outside_checkout=True,installed_result=json.loads((out/'independent-check.log').read_text('utf8')))
    except Exception as exc:report.update(status='failed',error=str(exc),code=getattr(exc,'code','E_BUILD'))
    report['ended_utc']=datetime.now(timezone.utc).isoformat();save();print(report['status'])


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--attempt',type=int,default=1);main(parser.parse_args().attempt)
