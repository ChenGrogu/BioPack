"""Build a separate candidate and exercise its installed validators on real files."""
from pathlib import Path
from datetime import datetime, timezone
import json
import os
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,write_json,sha256,require

CHECK = r'''
import gc,json,sys,hashlib
from pathlib import Path
import biopack
from biopack.common import ROOT,read_json,sha256,require
from biopack.integrity import check
from biopack.validation import validate_inputs,validate_output
from biopack.execution import helper_command
assert biopack.__version__=='0.8.4rc3'
assert Path(biopack.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
assert ROOT.is_relative_to(Path(sys.prefix).resolve())
probe=helper_command('singularity','sha256:'+'a'*64,str(Path.cwd()/'probe.sif'),Path.cwd()/'job',Path.cwd()/'out',{'execution':{'cpus':1,'memory_mb':24576,'seed':17,'timeout_seconds':180,'network':False}},'tool','image','request')
assert probe[probe.index('--tmpfs')+1]=='/tmp:rw,exec,size=8192m'
assert '/tmp:/tmp:rw' in probe and '--privileged' not in probe
out=Path(sys.argv[1]);bank=Path('D:/BioPack/profile-example-bank-20261128-03')
audit_root=Path('E:/paper2container/artifacts/gpb-implementation-20261129/core-audit-02')
manifest=read_json(bank/'manifest.json');audit=read_json(audit_root/'report.json')
assert sha256(bank/'manifest.json')==audit['manifest_sha256']
for name,digest in manifest['files'].items():
 p=(bank/name).resolve();assert p.is_relative_to(bank.resolve()) and sha256(p)==digest,name
changed=[]
for name,digest in manifest['engine_files'].items():
 ns,relative=name.split('/',1);base=Path(biopack.__file__).resolve().parent if ns=='code' else ROOT
 if sha256(base/relative)!=digest:changed.append(name)
assert set(changed)=={'code/validation.py','code/annotation_v2.py',
 'resources/task_specs/cell_annotation/reference_transfer_v2/spec.json',
 'resources/task_specs/differential_expression/bulk_design_counts/spec.json',
 'resources/task_specs/dimensionality_reduction/atac_binary_embedding/spec.json'},changed
r={'status':'running','version':biopack.__version__,'installed_root':str(ROOT),'isolated_flag':sys.flags.isolated,
 'manifest_sha256':sha256(bank/'manifest.json'),'audit_sha256':sha256(audit_root/'report.json'),
 'engine_changes_from_original_bank':changed,'catalogue':check(),'checks':[],
 'scientific_fits':0,'container_analysis':False,'historical_acceptance_changed':False,'candidate_deployed':False}
def save():out.write_text(json.dumps(r,indent=2)+'\n',encoding='utf8')
def validate(case,request_path,result_path=None):
 req=read_json(request_path);phase='input'
 row={'id':case['id'],'kind':case['kind'],'expected':case['expected']}
 try:
  _,loaded=validate_inputs(req,request_path.parent)
  if result_path is not None:
   phase='output';receipt=read_json(result_path)
   assert receipt['contract_id']==req['contract_id']
   assert receipt['status']==('expected_invalid_fixture' if case['kind']=='output_negative' else 'passed')
   validate_output(req,loaded,receipt['outputs']['core'],result_path.parent)
  row.update(observed='accepted',code=None)
 except Exception as exc:
  row.update(observed='rejected' if getattr(exc,'code',None) else 'execution_error',code=getattr(exc,'code',None),error=str(exc))
 row['phase']=phase;expected_code=case.get('expected_error_code',case.get('expected_code'))
 row['correct']=row['observed']==case['expected'] and (case['expected']=='accepted' or row['code']==expected_code)
 if case['kind']=='output_negative':row['correct']=row['correct'] and phase=='output'
 r['checks'].append(row);save();gc.collect();print(row['id'],row['observed'],row['correct'],flush=True)
save()
for case in manifest['cases']:
 rp=bank/case['request'];assert sha256(rp)==case['request_sha256']
 result=None
 if case['kind'] in ('output','output_negative'):
  result=bank/case['result'];assert sha256(result)==case['result_sha256']
 validate(case,rp,result)
for case in audit['cases']:
 validate(case,audit_root/case['id']/'request.json')
from biopack.catalog_examples import verify
bundled=verify();assert bundled['status']=='passed' and bundled['total']==18
r['bundled_examples']=bundled
r['checks'].extend(bundled['checks'])
r.update(status='passed_installed_candidate_checks' if all(x['correct'] for x in r['checks']) else 'failed_candidate_checks',
 passed=sum(x['correct'] for x in r['checks']),total=len(r['checks']))
save()
assert r['status']=='passed_installed_candidate_checks'
'''


def main():
    source=ROOT/'.development/gpb-0.8.4rc3'
    out=ROOT/'artifacts/gpb-core-completion-20261129/wheel-check-01';out.mkdir(exist_ok=False)
    target=ROOT/'.runtime/wheel-verification-084rc3-01'
    outside=Path('E:/BioPack/independent-wheel-084rc3-01');outside.mkdir(parents=True,exist_ok=False)
    report={'status':'running','started_utc':datetime.now(timezone.utc).isoformat(),'candidate_source':str(source),
            'source_changes_deployed':False,'commands':[]}
    env=os.environ.copy()
    for key in ('BIOPACK_ROOT','BIOPACK_INTERFACES_FILE','PYTHONPATH'):env.pop(key,None)
    env.update(UV_CACHE_DIR=str(ROOT/'.runtime/uv-cache'),BIOPACK_BUNDLE_REGISTRY=str(outside/'empty-bundles.json'),
        BIOPACK_ENVIRONMENT_REGISTRY=str(outside/'empty-environments.sqlite3'),BIOPACK_RUNTIME_CONFIG=str(outside/'no-runtime.json'))
    def save():write_json(out/'report.json',report)
    def call(name,args,cwd=out):
        with (out/(name+'.log')).open('wb') as log:
            p=subprocess.run(list(map(str,args)),cwd=cwd,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=900)
        report['commands'].append({'stage':name,'returncode':p.returncode,'log_sha256':sha256(out/(name+'.log'))});save()
        require(p.returncode==0,'E_CANDIDATE',name+' failed; keep log and original candidate')
    save()
    try:
        source_files={p.relative_to(source).as_posix():sha256(p) for p in source.rglob('*') if p.is_file() and not any(x in p.parts for x in ('__pycache__','.pytest_cache','build')) and not any(x.endswith('.egg-info') for x in p.parts)}
        write_json(out/'source-manifest.json',{'files':source_files})
        report['source_manifest_sha256']=sha256(out/'source-manifest.json');save()
        uv=ROOT/'.bootstrap/uv.exe';constraints=out/'build-constraints.txt';constraints.write_text('setuptools==80.9.0\n')
        call('build',[uv,'build','--wheel','--build-constraint',constraints,'--out-dir',out/'dist',source])
        wheel=next((out/'dist').glob('*.whl'));report.update(wheel=str(wheel),wheel_sha256=sha256(wheel));save()
        require(not target.exists(),'E_OUTPUT_EXISTS','Fresh install target required')
        call('venv',[uv,'venv','--python',sys.executable,target])
        python=target/'Scripts/python.exe'
        call('install',[uv,'pip','install','--python',python,str(wheel)+'[web,agent,mcp]'])
        (out/'installed-check.py').write_text(CHECK,encoding='utf8')
        call('independent-check',[python,'-I','-X','utf8',out/'installed-check.py',out/'installed-check.json'],outside)
        call('installed-cli-examples',[python,'-I','-X','utf8','-m','biopack.cli','catalog','verify-examples','--contract','cell_annotation/reference_transfer@2.0.0','--output',out/'cli-examples.json'],outside)
        require(__import__('json').loads((out/'cli-examples.json').read_text())['passed']==6,'E_CANDIDATE','Installed CLI example command failed')
        report.update(status='passed_candidate_install_and_full_file_checks',installed_environment=str(target),
            outside_working_directory=str(outside),scientific_container_acceptance='not_added')
    except Exception as exc:report.update(status='failed',error=str(exc),code=getattr(exc,'code',None))
    report['ended_utc']=datetime.now(timezone.utc).isoformat();save();print(report['status'],flush=True)

if __name__=='__main__':main()
