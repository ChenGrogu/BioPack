"""Check this interface-preview wheel independently of checkout imports."""
import os
from pathlib import Path
import subprocess
import sys
import zipfile
from biopack.common import read_json, sha256, write_json

root=Path(__file__).resolve().parents[1]
wheel=root/'artifacts/interfaces-dist/biopack_rna_atac-0.3.1-py3-none-any.whl'
target=root/'artifacts'/('interfaces-wheel-'+sha256(wheel)[:12])
target.mkdir(exist_ok=True)
with zipfile.ZipFile(wheel) as archive: archive.extractall(target)
script=r'''
import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import yaml
from biopack.common import ROOT,contract,read_json
from biopack.integrity import check
from biopack.interfaces.registry import interface_scope
from biopack.interfaces.fixtures import create_requests
from biopack.validation import validate_inputs
from biopack.packaging.generator import make_context
assert ROOT.is_relative_to(Path(sys.argv[1]))
result=check();assert result['profiles']==81 and result['validated_profiles']==0
print(result)
config=yaml.safe_load((ROOT/'examples/interfaces/custom-annotation.yaml').read_text(encoding='utf-8'))
work=Path(sys.argv[1])/'verification'
with interface_scope(config):
    spec=contract(config['contracts'][0]['contract_id'])
    for request in create_requests(spec,work/'inputs'):
        validate_inputs(read_json(request),request.parent)
    cap={'capability_id':'packaging_check_only','contract_id':spec['contract_id'],'source_ids':[],'entrypoint':'not_executed','required_assets':[],'evidence':[]}
    generated={'adapter_python':'# Structural packaging check only; no analysis claimed.\n','supporting_files':[],'pip_requirements':[],'apt_packages':[],'install_commands':[]}
    make_context(work/'context',cap,generated,{'sources':[]},'unbuilt-check-only')
    assert read_json(work/'context/interfaces/active.json')==config
    assert (work/'context/interfaces/defaults.yaml').is_file()
    assert 'BIOPACK_INTERFACES_FILE=' in (work/'context/Dockerfile').read_text()
print('Isolated wheel catalog, custom input validation and image context configuration passed; container execution not_run')
'''
env=os.environ.copy()
for key in ('BIOPACK_ROOT','BIOPACK_INTERFACES_FILE','PYTHONPATH'):env.pop(key,None)
env.update(BIOPACK_BUNDLE_REGISTRY=str(target/'empty-bundles.json'),BIOPACK_WORKFLOW_REGISTRY=str(target/'empty-workflows.json'))
proc=subprocess.run([sys.executable,'-I','-X','utf8','-c',script,str(target)],cwd=target,env=env,capture_output=True,text=True,encoding='utf-8')
(root/'artifacts/interfaces-wheel-validation.log').write_text(proc.stdout+proc.stderr,encoding='utf-8')
report={'status':'passed' if proc.returncode==0 else 'failed','path':str(wheel.relative_to(root)),'sha256':sha256(wheel),'size_bytes':wheel.stat().st_size,'log':'artifacts/interfaces-wheel-validation.log','scope':'Isolated wheel imports, catalog, actual custom input validation, generated image context configuration; no container execution'}
write_json(root/'artifacts/interfaces-wheel-validation.json',report)
print(report)
assert proc.returncode==0,proc.stdout+proc.stderr
