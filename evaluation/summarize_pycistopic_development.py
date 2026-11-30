"""Report all named development attempts, preserving the original study denominator."""
import argparse
from datetime import datetime,timezone
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json,write_json,sha256,require

TRIALS=['pycistopic-development-20261128-01','pycistopic-development-20261128-02',
        'pycistopic-development-20261129-01','pycistopic-development-20261129-02']


def summarize(output):
    output=Path(output);require(not output.exists(),'E_OUTPUT_EXISTS','Keep earlier status checkpoints')
    output.mkdir(parents=True);rows=[];evidence={}
    for name in TRIALS:
        folder=Path('D:/BioPack')/name;report=read_json(folder/'report.json')
        worker=folder/'pycistopic__full_development';state=read_json(worker/'state.json')
        calls=read_json(worker/'model/usage.json')['calls']
        observed=state.get('model_observed')
        input_tokens=sum((c.get('usage') or {}).get('input_tokens',0) for c in calls)
        output_tokens=sum((c.get('usage') or {}).get('output_tokens',0) for c in calls)
        if observed:
            require(observed['input_tokens']==input_tokens and observed['output_tokens']==output_tokens,
                'E_EVIDENCE','Model usage aggregation differs from worker receipt')
        attempts=state.get('attempts',[])
        rows.append(dict(id=name,status=report['status'],verdict=report.get('verdict','pending'),
            calls=len(calls),input_tokens=input_tokens,output_tokens=output_tokens,
            usage_complete=all(c.get('usage') for c in calls),elapsed_seconds=report.get('elapsed_seconds'),
            builds_passed=sum(r.get('build',{}).get('returncode')==0 for r in attempts),
            builds_failed=sum(r.get('build',{}).get('returncode') not in (0,None) for r in attempts),
            docker_tests_passed=sum(t['status']=='passed' for r in attempts for t in r.get('tests',[])),
            docker_tests_failed=sum(t['status']=='failed' for r in attempts for t in r.get('tests',[])),
            sif_tests_passed=sum(t['status']=='passed' for t in state.get('sif_tests',[])),
            sif_tests_failed=sum(t['status']=='failed' for t in state.get('sif_tests',[])),
            fidelity=report.get('fidelity','pending'),budget_compliant=report.get('budget_compliant'),
            last_error=state.get('error'),manual_adapter_edits=report['manual_adapter_edits'],cost=None))
        for p in (folder/'report.json',worker/'state.json',worker/'model/usage.json'):
            evidence[str(p)]=sha256(p)
    doc=dict(status='read_only_development_summary',created_utc=datetime.now(timezone.utc).isoformat(),
        scope='Already-exposed pycisTopic development attempts; not independent methods or primary heldout outcomes',
        primary_results_changed=False,monetary_cost='not_collected',rows=rows,evidence=evidence)
    write_json(output/'report.json',doc)
    lines=['# pycisTopic 开发尝试记录','',
        '以下各行是同一已见方法的开发重试，不是四个独立方法或正式保留集。运行中的一行只报告已完成的步骤；费用未采集。','',
        '| 尝试 | 终态 | 模型调用 | 输入 / 输出 tokens | 构建通过 / 失败 | Docker 通过 / 失败 | SIF 通过 / 失败 | 原方法比较 |',
        '|---|---|---:|---:|---:|---:|---:|---|']
    for r in rows:
        lines.append(f"| {r['id']} | {r['verdict']} | {r['calls']} | {r['input_tokens']:,} / {r['output_tokens']:,} | {r['builds_passed']} / {r['builds_failed']} | {r['docker_tests_passed']} / {r['docker_tests_failed']} | {r['sif_tests_passed']} / {r['sif_tests_failed']} | {r['fidelity']} |")
    (output/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
    return doc


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);a=p.parse_args()
    r=summarize(a.output);print(r['status'],len(r['rows']))
