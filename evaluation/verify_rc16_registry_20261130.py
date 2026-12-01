"""Installed-wheel registration checks using real bundles and isolated libraries."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, os, subprocess, sys

ROOT=Path(__file__).resolve().parents[1]
BASE=Path('D:/BioPack/gpb-capability-study-20261130')
OUT=ROOT/'artifacts/gpb-capability-execution-20261130/rc16-release-check-01'


def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    install=json.loads((ROOT/'artifacts/gpb-capability-execution-20261130/rc16-install-check-02/independent-install.json').read_text())
    assert install['status']=='passed'
    outside=BASE/'rc16-registration-outside-01';outside.mkdir(exist_ok=False)
    code=r'''
from pathlib import Path
import hashlib,json,os,sys
import biopack
from biopack.common import read_json,write_json,BioPackError
from biopack.registry import register_bundle
assert biopack.__version__=='0.8.4rc16'
assert Path(biopack.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
base=Path('D:/BioPack/gpb-capability-study-20261130')
sources=[base/'portable-limma-voom-03/bundle.json',base/'portable-macs3-03/bundle.json']
registered=[register_bundle(p) for p in sources]
sidecar=Path(os.environ['BIOPACK_BUNDLE_REGISTRY']);before=sidecar.read_bytes()
bundle=read_json(sources[0]);bundle['software_inventory']={'path':'software-inventory.json','sha256':'a'*64}
bad=Path.cwd()/'rejected-bundle.json';write_json(bad,bundle)
try:register_bundle(bad)
except BioPackError as error:
    assert error.code=='E_CHECKSUM'
    rejected={'code':error.code,'message':str(error)}
else:raise AssertionError('Malformed inventory accepted')
assert sidecar.read_bytes()==before
print(json.dumps({'status':'passed_installed_registration_checks','registered':registered,'rejected':rejected,
    'registry_preserved':True,'registry_sha256':hashlib.sha256(before).hexdigest(),'new_scientific_runs':0}))
'''
    script=outside/'registration-check.py';script.write_text(code,encoding='utf8')
    env=os.environ.copy()
    for key in ('BIOPACK_ROOT','BIOPACK_INTERFACES_FILE','PYTHONPATH'):env.pop(key,None)
    env.update(BIOPACK_BUNDLE_REGISTRY=str(outside/'bundles.json'),BIOPACK_ENVIRONMENT_REGISTRY=str(outside/'environments.sqlite3'),BIOPACK_RUNTIME_CONFIG=str(outside/'absent-runtime.json'))
    py=Path(install['installed_environment'])/'Scripts/python.exe'
    result=subprocess.run([str(py),'-I','-X','utf8',str(script)],cwd=outside,env=env,capture_output=True,timeout=120)
    (OUT/'installed-registration.stdout').write_bytes(result.stdout)
    (OUT/'installed-registration.stderr').write_bytes(result.stderr)
    assert result.returncode==0,result.stderr.decode('utf8',errors='replace')
    receipt=json.loads(result.stdout);assert receipt['status']=='passed_installed_registration_checks'
    receipt.update(created_utc=datetime.now(timezone.utc).isoformat(),wheel_sha256=install['wheel_sha256'],script_sha256=sha(script),driver_sha256=sha(__file__))
    (OUT/'installed-registration.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf8')
    print(receipt['status'])


if __name__=='__main__':main()
