"""Read-only accounting of terminal development attempts; no rejudging or fits."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json,write_json,sha256,require


def summarize(attempts, regression, output):
    output=Path(output)
    require(not output.exists(),'E_OUTPUT_EXISTS','Preserve earlier summaries')
    rows=[]
    for directory in attempts:
        root=Path(directory);worker=root/'pycistopic__full_development'
        report=read_json(root/'report.json');state=read_json(worker/'state.json')
        judge=root/'pycistopic__full_development.external-judge.json'
        verdict=read_json(judge);usage=read_json(worker/'model/usage.json')
        require(report['status']=='completed_development_attempt' and state['status']!='running',
                'E_RUNNING','Only terminal attempts may be summarized')
        require(sha256(judge)==report['external_judge_sha256'],'E_CHECKSUM','Judge receipt changed')
        totals={'calls':len(usage['calls']),'input_tokens':0,'output_tokens':0}
        for call in usage['calls']:
            u=call.get('usage')
            require(isinstance(u,dict),'E_MODEL_USAGE_UNKNOWN','Missing provider usage')
            for key in ('input_tokens','output_tokens'):
                value=u.get(key);require(type(value) is int and value>=0,'E_MODEL_USAGE_UNKNOWN','Invalid provider usage')
                totals[key]+=value
        require(all(state['model_observed'][k]==v for k,v in totals.items()),'E_ACCOUNTING','Usage ledger differs from state')
        tests=[t for a in state['attempts'] for t in a.get('tests',[])]+state.get('sif_tests',[])
        rows.append(dict(directory=str(root.resolve()),status=verdict['status'],fidelity=verdict['fidelity'],
            budget_compliant=verdict['budget_compliant'],model_usage=totals,elapsed_seconds=report['elapsed_seconds'],
            build_attempts=sum('build' in a for a in state['attempts']),
            successful_builds=sum(a.get('build',{}).get('returncode')==0 for a in state['attempts']),
            analysis_records=len(tests),passed_analysis_records=sum(t['status']=='passed' for t in tests),
            manual_adapter_edits=report['manual_adapter_edits'],
            stages=[{k:a[k] for k in ('index','status','stage','code','error') if k in a} for a in state['attempts']],
            files={str(p):sha256(p) for p in (root/'report.json',worker/'state.json',judge,worker/'model/usage.json',root/'frozen-files/index.json')}))
    tree=ET.parse(regression);suites=tree.findall('.//testsuite')
    counts={k:sum(int(s.get(k,0)) for s in suites) for k in ('tests','failures','errors','skipped')}
    counts['passed']=counts['tests']-counts['failures']-counts['errors']-counts['skipped']
    result=dict(status='terminal_development_accounting',created_utc=datetime.now(timezone.utc).isoformat(),
        primary_results_changed=False,heldout=False,attempts=rows,
        model_usage={k:sum(r['model_usage'][k] for r in rows) for k in ('calls','input_tokens','output_tokens')},
        monetary_cost=None,cost_status='not_collected',human_control_measurements=0,
        regression={**counts,'path':str(Path(regression).resolve()),'sha256':sha256(regression)},
        scope='Counts distinct terminal packaging attempts, not native feasibility, portable checks or biological success')
    write_json(output,result);return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--attempt',action='append',required=True)
    p.add_argument('--regression',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    result=summarize(a.attempt,a.regression,a.output)
    print({k:result[k] for k in ('status','model_usage','regression')})
