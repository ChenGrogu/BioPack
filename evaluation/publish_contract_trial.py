"""Import an actual development receipt for inspection, without queueing a job.

This never promotes classification/generation to container execution or adds an
image to the library. Historical jobs and original trial records are retained.
"""
import argparse
import shutil
from pathlib import Path
from biopack.common import read_json, write_json
from biopack.packaging.controller import record_contract_plans
from biopack.web.store import Store


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--trial',required=True);parser.add_argument('--state-dir',required=True)
    args=parser.parse_args();trial=Path(args.trial).resolve();receipt=read_json(trial/'acceptance.json')
    classification=read_json(trial/'classification.json');sources=read_json(trial/'selected-sources.json')
    store=Store(args.state_dir)
    marker=trial/'workbench-import.json'
    if marker.exists():
        previous=read_json(marker);store.get(previous['job_id']);print(previous);return
    if store.pending():raise RuntimeError('Wait for active workbench jobs before importing development evidence')
    payload={'mode':'package','goal':'研发验证导入：Scanpy 1.9.1 契约规划、真实输入预检与代码生成；未构建新镜像',
             'validation':'user','selected_model':{'provider':'codex','model':receipt['model']},
             'development_import':str(trial),'import_policy':'Actual development records; not a browser-submitted packaging run or publication holdout'}
    job=store.create(payload);folder=store.root/'jobs'/job['id'];out=folder/'output'
    shutil.copytree(trial,out)
    write_json(out/'sources/sources.json',sources)
    state={'status':'blocked','capabilities':{}}
    for cap in classification['capabilities']:
        cid=cap['capability_id'];check=out/'methods'/cid/'input-preflight.json'
        state['capabilities'][cid]={'status':'blocked','input_preflight':read_json(check) if check.exists() else {'status':'not_run'},
            'fidelity':'not_run','attempts':[],'error':{'code':'E_RUNTIME_HOST','message':'Development trial only; Docker daemon unavailable; generated code not executed'},
            'development_generation':next((c.get('generation','not_run') for c in receipt.get('capabilities',[]) if c['capability_id']==cid),'not_run')}
    write_json(out/'state.json',state);record_contract_plans(out,classification,sources,state)
    summary={'status':'blocked','delivery_status':'not_run','console_elapsed_seconds':receipt['elapsed_seconds'],
             'error':{'code':'E_RUNTIME_HOST','message':'研发记录导入。映射与输入预检通过不代表镜像执行；Docker 不可用，未构建或运行新镜像。'},
             'development_receipt':receipt,'original_trial':str(trial)}
    write_json(folder/'completion.json',summary)
    (folder/'worker.log').write_text('Imported actual development evidence for inspection. No web job was queued; no generated code was executed.\n',encoding='utf-8')
    store.update(job['id'],'blocked',summary)
    result={'job_id':job['id'],'trial':str(trial),'workbench':str(store.root),'status':'imported_development_evidence'}
    write_json(marker,result);print(result)


if __name__=='__main__':main()
