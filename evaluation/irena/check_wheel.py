"""Exercise packaged schemas and validators without the source checkout/registry."""
import os,subprocess,sys,zipfile
from pathlib import Path
from biopack.common import read_json,write_json,sha256
root=Path(__file__).resolve().parents[2]
wheel=root/'artifacts/dist/biopack_rna_atac-0.3.1-py3-none-any.whl'
target=root/'artifacts/wheel-irena-release';target.mkdir(exist_ok=True)
with zipfile.ZipFile(wheel) as archive:archive.extractall(target)
script='''
import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from biopack.common import ROOT,read_json,BioPackError
from biopack.integrity import check
from biopack.validation import validate_inputs
assert ROOT.is_relative_to(Path(sys.argv[1]))
print(ROOT);print(check())
for name in ('trajectory','modules','grn','refinement','module_network'):
    base=ROOT/'examples/irena'
    validate_inputs(read_json(base/(name+'.json')),base)
    try:validate_inputs(read_json(base/('invalid-'+name+'.json')),base)
    except BioPackError:pass
    else:raise AssertionError('Invalid example passed')
print('Packaged positive and negative RNA workflow requests passed')
'''
environment=os.environ.copy();environment.pop('BIOPACK_ROOT',None)
environment.update(BIOPACK_BUNDLE_REGISTRY=str(target/'empty-bundle-registry.json'),BIOPACK_WORKFLOW_REGISTRY=str(target/'empty-workflow-registry.json'))
proc=subprocess.run([sys.executable,'-I','-c',script,str(target)],env=environment,cwd=target,capture_output=True,text=True)
(root/'artifacts/wheel-validation-0.3.1.log').write_text(proc.stdout+proc.stderr,encoding='utf-8')
assert proc.returncode==0,proc.stdout+proc.stderr
record={'status':'passed','path':str(wheel.relative_to(root)),'sha256':sha256(wheel),'size_bytes':wheel.stat().st_size,'validation':'artifacts/wheel-validation-0.3.1.log','scope':'Isolated wheel import, catalog integrity, five actual positive/negative request validation pairs; no container execution claim'}
write_json(root/'artifacts/wheel-validation-0.3.1.json',record)
acceptance=read_json(root/'acceptance.json');acceptance['wheel']=record;write_json(root/'acceptance.json',acceptance)
print(record)
