"""Exercise delivered wheel resources outside the checkout; no scientific fits."""
from pathlib import Path
import sys,os,subprocess,json,time
ROOT=Path(__file__).resolve().parents[1]
CHECK=r'''
import biopack,json,sys,copy,gc
from pathlib import Path
from biopack.common import ROOT,read_json,sha256
from biopack.validation import validate_inputs
from biopack.catalog_examples import verify
assert biopack.__version__=='0.8.4rc13'
assert Path(biopack.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
assert ROOT.is_relative_to(Path(sys.prefix).resolve())
out=Path(sys.argv[1]);examples=verify();assert examples['status']=='passed'
report=dict(status='running',installed_module=biopack.__file__,resource_root=str(ROOT),examples=examples,checks=[],scientific_fits=0,container_analyses=0,lifecycle_promotion=False)
def save():out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
save()
path=Path('D:/BioPack/gpb-capability-study-20261130/wnn-requests-01/10k_PBMC_Multiome_nextgem_Chromium_X.json');req=read_json(path)
for label,bad in [('full_real_paired_input',False),('reject_fragment_unit_in_insertion_profile',True)]:
    value=copy.deepcopy(req)
    if bad:value['inputs']['atac']['unit']='fragment'
    try:
        spec,loaded=validate_inputs(value,path.parent);del loaded;observed='accepted';code=None
    except Exception as exc:observed='rejected' if getattr(exc,'code',None) else 'execution_error';code=getattr(exc,'code',None)
    correct=observed==('rejected' if bad else 'accepted')
    report['checks'].append(dict(case=label,status='passed' if correct else 'failed',observed=observed,code=code,original_request_sha256=sha256(path)));save();gc.collect()
report['status']='passed' if all(r['status']=='passed' for r in report['checks']) else 'failed';save()
assert report['status']=='passed'
'''


def main():
    out=ROOT/'artifacts/gpb-capability-execution-20261130/rc13-installed-semantics-01';out.mkdir(exist_ok=False)
    outside=ROOT/'.runtime/rc13-semantic-outside-01';outside.mkdir(exist_ok=False)
    script=out/'check.py';script.write_text(CHECK,encoding='utf8')
    env=os.environ.copy()
    for k in ('BIOPACK_ROOT','BIOPACK_INTERFACES_FILE','PYTHONPATH'):env.pop(k,None)
    env.update(BIOPACK_BUNDLE_REGISTRY=str(outside/'empty-bundles.json'),BIOPACK_ENVIRONMENT_REGISTRY=str(outside/'empty-environments.sqlite3'),BIOPACK_RUNTIME_CONFIG=str(outside/'absent-runtime.json'))
    start=time.monotonic()
    with (out/'check.log').open('wb') as log:
        p=subprocess.run([str(ROOT/'.runtime/rc13-independent-install/Scripts/python.exe'),'-I','-X','utf8',str(script),str(out/'checks.json')],cwd=outside,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=600)
    report=dict(status='passed' if p.returncode==0 else 'failed',returncode=p.returncode,elapsed_seconds=time.monotonic()-start,scope='Independent installed validators and file-backed examples; not scientific analysis')
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8');print(report,flush=True)


if __name__=='__main__':main()
