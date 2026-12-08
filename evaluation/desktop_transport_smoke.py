"""Real Docker I/O transport check, explicitly not a scientific analysis."""
import hashlib
import json
import os
from pathlib import Path
import sys
from biopack import process

root=Path(sys.argv[1]).resolve();root.mkdir(parents=True,exist_ok=True)
os.environ['BIOPACK_RUNTIME_CONFIG']=str(root/'unconfigured-runtime.json')
os.environ.pop('BIOPACK_WSL_DISTRO',None)
source=root/'input';source.mkdir(exist_ok=True);out=root/'output';out.mkdir(exist_ok=True)
(source/'input.json').write_text('{"purpose":"desktop transport check"}\n',encoding='utf-8')
image='python:3.12-slim-bookworm'
inspect=process.run(['docker','image','inspect',image,'--format','{{.Id}}'],capture_output=True,text=True,timeout=15)
if inspect.returncode:raise RuntimeError(inspect.stderr)
code="import hashlib,json,pathlib;data=pathlib.Path('/inputs/input.json').read_bytes();pathlib.Path('/outputs/receipt.json').write_text(json.dumps({'sha256':hashlib.sha256(data).hexdigest()}))"
args=['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges',
      '--user','65534:65534','--cpus','1','--memory','128m','--mount',f'type=bind,source={source},target=/inputs,readonly',
      '--mount',f'type=bind,source={out},target=/outputs',inspect.stdout.strip(),'python','-c',code]
p=process.run(args,capture_output=True,text=True,timeout=45)
assert p.returncode==0,p.stderr
assert json.loads((out/'receipt.json').read_text())['sha256']==hashlib.sha256((source/'input.json').read_bytes()).hexdigest()
(root/'acceptance.json').write_text(json.dumps({'status':'passed','scope':'Docker read-only input/write output transport only; no scientific algorithm test',
 'image_id':inspect.stdout.strip(),'returncode':p.returncode,'runtime':'native Docker on Windows','network':'none','input_sha256':hashlib.sha256((source/'input.json').read_bytes()).hexdigest()},indent=2))
