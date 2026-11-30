"""Development trial on previously captured real sources; never a held-out benchmark.

Uses a real configured Codex model, then validates real input files. Generated
code is saved and syntax/pin checked but NEVER executed on the host.
"""
import argparse
import copy
import subprocess
import time
from pathlib import Path

from biopack.common import ROOT, read_json, sha256, write_json
from biopack.interfaces.registry import interface_scope
from biopack.packaging.controller import agent_hash, frozen_hash, record_contract_plans
from biopack.packaging.contracts import preflight
from biopack.packaging.evidence import query_index
from biopack.packaging.generator import generate
from biopack.packaging.model import Model
from biopack.packaging.planner import discover


def main():
    p=argparse.ArgumentParser();p.add_argument('--sources',required=True);p.add_argument('--output',required=True)
    p.add_argument('--request',action='append',required=True);p.add_argument('--model',default='gpt-6-astra');args=p.parse_args()
    folder=Path(args.output).resolve();folder.mkdir(parents=True,exist_ok=False)
    report=read_json(args.sources);write_json(folder/'selected-sources.json',report)
    receipt={'status':'running','scope':'development replay of real pinned source evidence; new actual model calls',
             'source_report_sha256':sha256(args.sources),'agent_sha256':agent_hash(),'contracts_sha256':frozen_hash(),
             'model':args.model,'manual_interventions':['developer selected an existing development source and QC task'],
             'docker':'not_run','apptainer':'not_run','singularity':'not_run','scientific_fidelity':'not_run',
             'requests':[{'path':str(Path(x).resolve()),'sha256':sha256(x)} for x in args.request]}
    write_json(folder/'trial-protocol.json',receipt)
    started=time.monotonic();model=Model({'provider':'codex','model':args.model,'codex_transport':'https','max_calls':4,'timeout_seconds':240},folder/'model')
    try:
        config={'version':'1.0.0','mode':'defaults','preferred_contracts':['cell_qc/rna_counts@1.0.0'],'contracts':[]}
        with interface_scope(config):
            write_json(folder/'interface-configuration.json',config)
            result=discover(model,report,'本轮研发验证只接入 Scanpy 的 RNA counts 质量评估及按 min_counts/min_genes 筛选用法。精确保留论文使用的 Scanpy 1.9.1；输入为 counts，输出为逐细胞 object_id,total_counts,n_genes,keep。此次不覆盖论文其他分析步骤，不声称复现全文。对接口逐字段给出真实代码证据，不为缺失信息编造兼容性。',{'os':'linux','architecture':'amd64','device':'cpu','offline':True,'python_environment':'isolated'})
            write_json(folder/'classification.json',result);record_contract_plans(folder,result,report)
            receipt['capabilities']=[]
            for cap in result['capabilities']:
                item={'capability_id':cap['capability_id'],'classification':cap['status'],'mapping':cap.get('contract_assessment')}
                receipt['capabilities'].append(item)
                if cap['status']!='matched':continue
                out=folder/'methods'/cap['capability_id'];out.mkdir(parents=True)
                write_json(out/'execution-plan.json',cap['execution_plan'])
                inputs=preflight(cap['execution_plan'],args.request,out/'input-preflight.json');item['input_preflight']=inputs['status']
                if inputs['status']!='passed':continue
                cap['python_environment']='isolated'
                code=generate(model,cap,report);write_json(out/'generation.json',code)
                (out/'generated_adapter.py').write_text(code['adapter_python'],encoding='utf-8')
                item['generation']='syntax_and_dependency_constraints_passed; execution_not_run'
            sid=next(s['source_id'] for s in report['sources'] if s['kind']=='repository')
            good=query_index(folder,'counts calculate_qc_metrics',source_id=sid)
            bad=query_index(folder,'counts',source_id=sid,revision='definitely-not-the-captured-version')
            write_json(folder/'retrieval-check.json',{'actual_version_hits':len(good['hits']),'wrong_version_hits':len(bad['hits']),'version_fallback':bad['version_fallback']})
        probe=subprocess.run(['docker','version','--format','{{json .Server}}'],capture_output=True,text=True,timeout=15)
        write_json(folder/'runtime-probe.json',{'returncode':probe.returncode,'stdout':probe.stdout,'stderr':probe.stderr})
        receipt['docker']='blocked' if probe.returncode else 'not_run'
        receipt['runtime_reason']=probe.stderr.strip() if probe.returncode else 'This trial does not build or run generated code'
        receipt['status']='passed' if any(c.get('generation') and c.get('input_preflight')=='passed' for c in receipt['capabilities']) else 'blocked'
    except Exception as exc:
        receipt.update(status='failed',error={'code':getattr(exc,'code','E_TRIAL'),'message':str(exc)})
    finally:
        receipt.update(elapsed_seconds=time.monotonic()-started,model_usage=model.usage,
                       agent_unchanged=receipt['agent_sha256']==agent_hash(),contracts_unchanged=receipt['contracts_sha256']==frozen_hash())
        write_json(folder/'acceptance.json',receipt)
        print({'status':receipt['status'],'output':str(folder),'elapsed_seconds':receipt['elapsed_seconds']},flush=True)
    return int(receipt['status']!='passed')


if __name__=='__main__':raise SystemExit(main())
