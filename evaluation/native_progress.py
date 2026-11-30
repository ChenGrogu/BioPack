"""Read current transport status before interpreting old scientific trace files."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import read_json, require


def sample(path):
    path=Path(path); report=read_json(path)
    result=dict(report_status=report['status'], active=False, scientific_fit_complete=False)
    if report['status'] != 'running':
        result.update(code=report.get('code'), error=report.get('error'),
                      completed_scientific_fits=report.get('completed_scientific_fits',0))
        return result
    if not report.get('container_name'):
        result['status']='preparing_no_persisted_container_identity'
        return result
    try:
        with process.runtime_session():
            checked=process.run(['docker','inspect',report['container_name']],capture_output=True,text=True,timeout=20)
        require(checked.returncode==0,'E_RUNTIME_HOST','Cannot verify container state')
        info=json.loads(checked.stdout)[0]
        command=report['command']; expected_image=command[command.index('--entrypoint')+2]
        require(info['Config']['Labels'].get('biopack.reference.owner')==report['owner_label']
                and info['Image']==expected_image,'E_OWNERSHIP','Container identity differs')
        result.update(container_state=info['State'],active=bool(info['State']['Running']),
                      status='running_verified_container' if info['State']['Running'] else 'container_stopped_report_not_finalized')
    except Exception as exc:
        result.update(status='runtime_unverified',code=getattr(exc,'code','E_RUNTIME_HOST'),error=str(exc))
        return result
    traces=[]
    for file in (path.parent/'output').glob('worker-*.jsonl'):
        lines=file.read_text(encoding='utf8').splitlines()
        # A concurrent writer may have left one incomplete last line.
        events=[]
        for i,line in enumerate(lines):
            try:events.append(json.loads(line))
            except json.JSONDecodeError:
                if i != len(lines)-1:raise
        if events:
            traces.append(dict(last_observed_event={k:events[-1].get(k) for k in ('event','function','invocation','elapsed_seconds')},
                completed_sampling_iterations=sum(e['event']=='return' and e['function']=='_sample_topics' for e in events)))
    result['last_recorded_traces']=traces
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--report',required=True)
    print(json.dumps(sample(p.parse_args().report),indent=2))
