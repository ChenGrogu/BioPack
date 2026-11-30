"""Run the bulk pilot's independent references under the same immutable Docker image."""
import argparse
import json
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.arena import verify
from biopack.common import ROOT, read_json, write_json, sha256, require


def reference_scripts(protocol):
    defaults={'python':'evaluation/arena_bulk_reference.py','r':'evaluation/arena_edger_reference.R'}
    scripts={key:Path(protocol.get('scripts',{}).get(key,ROOT/value)).resolve() for key,value in defaults.items()}
    frozen={Path(name).resolve():digest for name,digest in protocol['files'].items()}
    for path in scripts.values():
        require(path in frozen and path.is_file() and sha256(path)==frozen[path],
                'E_CHECKSUM','Selected reference script is not pinned in the protocol')
    return scripts


def run(report_path, protocol_path, destination):
    report_path=Path(report_path).resolve(); destination=Path(destination).resolve()
    require(not destination.exists(), 'E_OUTPUT_EXISTS', 'Use a new reference attempt directory')
    protocol=read_json(protocol_path)
    for name,digest in protocol['files'].items():
        require(sha256(name)==digest,'E_CHECKSUM','Independent reference script changed after protocol freeze')
    scripts=reference_scripts(protocol)
    report=read_json(report_path); lock=read_json(report_path.parent/'lock.snapshot.json');verify(lock)
    require(len(lock['runtimes'])==1 and lock['runtimes'][0]['backend']=='docker','E_RUNTIME','Docker-only pilot reference runner')
    destination.mkdir(parents=True)
    image=lock['runtimes'][0]['image']; rows=[]
    for row in report['runs']:
        receipt={'method':row['method'],'dataset':row['dataset'],'status':'not_run'}
        if row['status']!='passed':
            receipt['reason']='No accepted adapter output';rows.append(receipt);continue
        ds=next(x for x in lock['datasets'] if x['id']==row['dataset'])
        request=Path(ds['request']); actual=Path(row['output'])
        result=read_json(actual/'result.json'); core=result['outputs']['core']
        require(sha256(actual/core['path'])==core['sha256'],'E_CHECKSUM','Adapter output changed')
        output=destination/row['dataset']/row['method'];output.mkdir(parents=True)
        cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532',
             '--cap-drop','ALL','--security-opt','no-new-privileges','--cpus','1','--memory','4096m',
             '--tmpfs','/tmp:rw,noexec,nosuid,size=256m','--workdir','/outputs',
             '-e','HOME=/outputs','-e','OPENBLAS_NUM_THREADS=1','-e','OMP_NUM_THREADS=1']
        for source,target,ro in [(request.parent,'/inputs',True),(actual,'/actual',True),(output,'/outputs',False),
            (scripts['python'],'/reference/run.py',True),
            (scripts['r'],'/reference/arena_edger_reference.R',True)]:
            cmd+=['--mount',f'type=bind,source={source},target={target}'+(',readonly' if ro else '')]
        cmd+=['--entrypoint','python',image,'/reference/run.py','--method',row['method'],
              '--request','/inputs/'+request.name,'--actual','/actual/'+core['path'],'--output','/outputs']
        start=time.monotonic()
        try:
            with (output/'runtime.log').open('w',encoding='utf-8') as log:
                completed=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=300)
            comparison=read_json(output/'comparison.json') if (output/'comparison.json').is_file() else None
            receipt.update(status='passed' if completed.returncode==0 and comparison and comparison['status']=='passed' else 'failed',
                           returncode=completed.returncode,comparison=comparison)
        except Exception as exc:
            receipt.update(status='failed',error=str(exc))
        receipt.update(elapsed_seconds=time.monotonic()-start,command=cmd,output=str(output),image_id=image)
        rows.append(receipt);write_json(destination/'report.json',{'runs':rows,'status':'running'})
    summary={'status':'passed' if rows and all(x['status']=='passed' for x in rows) else 'incomplete',
             'runs':rows,'passed':sum(x['status']=='passed' for x in rows),'planned':len(report['runs']),
             'source_report_sha256':sha256(report_path),'protocol_sha256':sha256(protocol_path),
             'runner_sha256':sha256(__file__),'model_calls':0,'scope':protocol['scope']}
    write_json(destination/'report.json',summary)
    return {k:v for k,v in summary.items() if k!='runs'}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--report',required=True);p.add_argument('--protocol',required=True);p.add_argument('--output',required=True)
    args=p.parse_args();print(json.dumps(run(args.report,args.protocol,args.output),indent=2))
