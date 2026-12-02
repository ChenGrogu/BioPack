"""Dependency-free exported benchmark preparation runner. No science in host Python."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
try:
    from biopack import process as subprocess
except ModuleNotFoundError:
    import subprocess


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle',action='append',required=True,help='ENTRY_ID=/path/to/bundle.json')
    parser.add_argument('--runtime',choices=['docker','singularity','apptainer'],default='docker')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args(argv);root=Path(__file__).resolve().parent
    plan=json.loads((root/'preparation.json').read_text(encoding='utf-8'))
    if plan['status']!='passed':raise ValueError('Preparation did not pass')
    for name,checksum in plan['files'].items():
        path=(root/name).resolve()
        if not path.is_relative_to(root) or not path.is_file() or sha(path)!=checksum:raise ValueError('Changed prepared file: '+name)
    selected={}
    for raw in args.bundle:
        key,path=raw.split('=',1)
        if key in selected:raise ValueError('Duplicate delivery selection')
        selected[key]=Path(path).resolve()
    if set(selected)!={m['entry_id'] for m in plan['methods']}:raise ValueError('Supply exactly the frozen method entries')
    for method in plan['methods']:
        path=selected[method['entry_id']];launcher=path.parent/'run.py'
        if sha(path)!=method['bundle_sha256'] or not method['launcher_sha256'] or sha(launcher)!=method['launcher_sha256']:
            raise ValueError('Bundle or launcher differs from prepared delivery')
        if args.runtime!='docker' and not method['has_sif']:raise ValueError('Selected delivery has no native SIF')
    args.output=args.output.resolve();args.output.mkdir(parents=True,exist_ok=False)
    ledger={'preparation_sha256':sha(root/'preparation.json'),'runtime':args.runtime,'attempts':[],
            'fidelity':'not_run','scientific_performance':'not_evaluated'}
    for method in plan['methods']:
        for number,request in enumerate(plan['requests']):
            target=args.output/(method['entry_id']+'-'+str(number));begin=time.monotonic()
            # Recheck the same shared bytes before every execution, not only once.
            for name,checksum in plan['files'].items():
                if sha(root/name)!=checksum:raise ValueError('Prepared file changed during execution')
            command=[sys.executable,str(selected[method['entry_id']].parent/'run.py'),'--bundle',str(selected[method['entry_id']]),
                '--request',str(root/request['path']),'--output',str(target),'--runtime',args.runtime]
            record={'entry_id':method['entry_id'],'request_sha256':request['sha256'],'output':str(target),
                    'status':'running','started':time.time(),'fidelity':'not_run'}
            ledger['attempts'].append(record)
            receipt=args.output/'outcomes.json';receipt.write_text(json.dumps(ledger,indent=2),encoding='utf-8')
            try:
                with (args.output/(target.name+'.log')).open('w',encoding='utf-8') as log:
                    run=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,text=True)
                result_path=target/'result.json'
                result=json.loads(result_path.read_text(encoding='utf-8')) if result_path.is_file() else {}
                passed=run.returncode==0 and result.get('status')=='passed' and result.get('contract_id')==plan['contract_id']
                record.update(status='passed' if passed else 'failed',returncode=run.returncode,
                              result_sha256=sha(result_path) if result_path.is_file() else None)
            except Exception as exc:record.update(status='failed',error=str(exc))
            record['elapsed_seconds']=time.monotonic()-begin
            receipt.write_text(json.dumps(ledger,indent=2),encoding='utf-8')
    return int(any(r['status']!='passed' for r in ledger['attempts']))


if __name__=='__main__':
    raise SystemExit(main())
