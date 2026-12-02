"""Standard-library launcher copied into original software containers only."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time


def beneath(path, root):
    try: path.relative_to(root); return True
    except ValueError: return False

def main():
    parser=argparse.ArgumentParser(description='BioPack original-environment launcher; scientific interface not yet qualified')
    parser.add_argument('action',choices=['describe','run-native']);parser.add_argument('--request');parser.add_argument('--output')
    args=parser.parse_args();plan=json.loads(Path('/opt/native/environment.json').read_text())
    if args.action=='describe':
        print(json.dumps({'environment':plan,'standard_interface':'not_validated','scientific_analysis':'not_run'}));return 0
    if not args.request or not args.output:parser.error('run-native requires --request and --output')
    request=json.loads(Path(args.request).read_text());output=Path(args.output).resolve()
    if not beneath(output,Path('/outputs')):parser.error('Output must be under /outputs')
    output.mkdir(parents=True,exist_ok=True)
    if (output/'result.json').exists():parser.error('Output already contains a previous result; choose a new directory')
    flow=next((w for w in plan['workflows'] if w['id']==request.get('workflow_id')),None)
    if flow is None:parser.error('Unknown workflow')
    if set(request)-{'workflow_id','inputs','parameters'}:parser.error('Unknown request fields')
    inputs=request.get('inputs',{});parameters=request.get('parameters',{});defaults={p['name']:p['default'] for p in flow['parameters']}
    if set(inputs)!=set(flow['inputs']) or set(parameters)-set(defaults):parser.error('Input/parameter names differ from workflow description')
    for path in inputs.values():
        p=Path(path).resolve()
        if not p.is_file() or not any(beneath(p,Path(root)) for root in ('/inputs','/assets')):parser.error('Inputs must be existing files below /inputs or /assets')
    if not all(isinstance(v,(str,int,float,bool)) for v in parameters.values()):parser.error('Parameters must be scalar values')
    values={**defaults,**{k:str(v) for k,v in parameters.items()},**inputs,'output':str(output)}
    command=[a.format_map(values) for a in flow['argv']];start=time.time()
    with (output/'original-method.log').open('w') as log:
        result=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,cwd='/work',env={**os.environ,'WANDB_MODE':'disabled'})
    receipt={'status':'executed_unvalidated' if result.returncode==0 else 'failed','exit_code':result.returncode,'elapsed_seconds':time.time()-start,'argv':command,'workflow_id':flow['id'],'standard_interface':'not_validated','original_method_comparison':'not_run','output_validation':'not_run'}
    (output/'result.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt));return result.returncode


if __name__=='__main__':raise SystemExit(main())
