"""Launch frozen independent annotation references only for accepted outputs."""
import argparse
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.arena import verify
from biopack.common import read_json,write_json,sha256,require,resolve


def run(report_path,protocol_path,output):
    report_path=Path(report_path).resolve();protocol_path=Path(protocol_path).resolve();output=Path(output).resolve()
    require(not output.exists(),'E_OUTPUT_EXISTS','Preserve previous reference attempts')
    protocol=read_json(protocol_path)
    for name,digest in protocol['files'].items():require(sha256(name)==digest,'E_CHECKSUM','Independent reference changed')
    script=Path(protocol['script']);require(str(script) in protocol['files'],'E_CHECKSUM','Reference script not frozen')
    report=read_json(report_path);lock=read_json(report_path.parent/'lock.snapshot.json');verify(lock)
    require(len(lock['runtimes'])==1 and lock['runtimes'][0]['backend']=='docker','E_RUNTIME','This reference launcher requires one Docker runtime')
    image=lock['runtimes'][0]['image'];rows=[];output.mkdir(parents=True)
    host_failed=False
    for row in report['runs']:
        item={'method':row['method'],'dataset':row['dataset'],'status':'not_run','execution_requested':False}
        if row['status']!='passed':
            item['reason']='No accepted adapter output';rows.append(item);continue
        if host_failed:
            item.update(status='blocked',reason='Previous host launch failed');rows.append(item);continue
        ds=next(d for d in lock['datasets'] if d['id']==row['dataset']);request=Path(ds['request'])
        actual=Path(row['output']);result=read_json(actual/'result.json');core=result['outputs']['core']
        require(sha256(resolve(actual,core['path']))==core['sha256'],'E_CHECKSUM','Accepted output changed')
        # Request parents contain only query/reference/request. Reject accidentally
        # broad directory mounts before exposing any independent-reference input.
        req=read_json(request);allowed={request.resolve()}
        for descriptor in req['inputs'].values():
            path=resolve(request.parent,descriptor['path'])
            require(path.parent==request.parent,'E_PATH','Independent reference expects a self-contained input directory')
            allowed.add(path)
        require({p.resolve() for p in request.parent.iterdir()}==allowed,'E_EVAL_LEAK','Input directory contains additional files')
        destination=output/row['dataset']/row['method'];destination.mkdir(parents=True)
        command=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges','--cpus','1','--memory','2048m','--tmpfs','/tmp:rw,noexec,nosuid,size=128m','--workdir','/outputs','-e','HOME=/outputs','-e','OPENBLAS_NUM_THREADS=1','-e','OMP_NUM_THREADS=1']
        for source,target,ro in [(request.parent,'/inputs',True),(actual,'/actual',True),(destination,'/outputs',False),(script,'/reference/run.py',True)]:
            command+=['--mount',f'type=bind,source={source},target={target}'+(',readonly' if ro else '')]
        command+=['--entrypoint','python',image,'/reference/run.py','--method',row['method'],'--request','/inputs/'+request.name,'--actual','/actual/'+core['path'],'--output','/outputs']
        item.update(execution_requested=True,command=command,image=image);start=time.monotonic()
        try:
            with (destination/'runtime.log').open('w',encoding='utf-8') as log:
                completed=process.run(command,stdout=log,stderr=process.STDOUT,timeout=180)
            comparison=read_json(destination/'comparison.json') if (destination/'comparison.json').is_file() else None
            host_failed=completed.returncode==125
            item.update(status='blocked' if host_failed else 'passed' if completed.returncode==0 and comparison and comparison['status']=='passed' else 'failed',returncode=completed.returncode,comparison=comparison)
        except Exception as exc:item.update(status='failed',error=str(exc))
        item['elapsed_seconds']=time.monotonic()-start;rows.append(item)
        write_json(output/'report.json',{'status':'running','runs':rows})
    verify(lock)
    final={'status':'passed' if rows and all(r['status']=='passed' for r in rows) else 'not_run' if all(r['status']=='not_run' for r in rows) else 'incomplete','planned':len(rows),'passed':sum(r['status']=='passed' for r in rows),'runs':rows,'source_report_sha256':sha256(report_path),'protocol_sha256':sha256(protocol_path),'model_calls':0}
    write_json(output/'report.json',final)
    return {k:v for k,v in final.items() if k!='runs'}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--report',required=True);p.add_argument('--protocol',required=True);p.add_argument('--output',required=True);a=p.parse_args();print(run(a.report,a.protocol,a.output))
