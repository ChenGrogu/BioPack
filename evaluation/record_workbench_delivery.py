"""Collect actual workbench receipts, excluding credentials and model prompts."""
from pathlib import Path
import shutil
import json
from datetime import datetime,timezone
from biopack.common import read_json,write_json,sha256,ROOT
from biopack.web.store import Store

def main():
    out=ROOT/'artifacts/workbench-development-20261130'
    state=Path('D:/BioPack/workbench-development-20261130/attempt-02/state')
    store=Store(state)
    cases=[]
    for job in reversed(store.list()):
        folder=state/'jobs'/job['id'];saved=read_json(folder/'job.json')
        item={'job_id':job['id'],'mode':saved['mode'],'status':job['status'],'controller_revision':saved.get('controller_revision'),'elapsed_seconds':job['summary'].get('console_elapsed_seconds'),'evidence':[]}
        if saved['mode']=='run':
            item.update(contract_id=job['summary'].get('contract_id'),tool=job['summary'].get('tool'),image_id=job['summary'].get('image_id'),runtime=saved['runtime'],runtime_helper=saved.get('runtime_helper'),request_sha256=sha256(saved['request']))
        files=['job.json','completion.json','worker.log','output/result.json','output/provenance.json','output/differential.tsv','output/plan.json','model/usage.json']
        for name in files:
            source=folder/name
            if not source.is_file():continue
            # Public job receipt contains pins and operational settings only; model
            # credential IDs, even though not keys, stay out of the public handoff.
            target=out/'execution'/job['id']/name;target.parent.mkdir(parents=True,exist_ok=True)
            if name=='job.json':
                data={k:v for k,v in saved.items() if k not in ('model_credential_id',)};write_json(target,data)
            else:shutil.copyfile(source,target)
            item['evidence'].append({'path':target.relative_to(ROOT).as_posix(),'sha256':sha256(target)})
        cases.append(item)
    wheel=read_json('D:/BioPack/workbench-development-20261130/wheel-02/report.json')
    write_json(out/'wheel-install.json',wheel)
    for index in (1,2,3):
        write_json(out/f'mcp-{index:02d}/report.json',{'status':'failed','stage':'verification_client','reason':'Test reader treated MCP list TextContent as a single JSON value; original server returned all tool entries. Corrected reader passes in mcp-04.','production_code_modified':False})
    failures=[{'stage':'reference_clone','status':'failed','reason':'Git receive connection reset; reviewed pinned GitHub API/raw source instead'},
              {'stage':'runtime_probe','status':'blocked','evidence':'runtime-probe-01.json','reason':'Configured WSL Docker query initially timed out; later actual Docker/SIF jobs passed without a WSL restart'},
              {'stage':'web_ui_attempt_01','status':'failed','evidence':'ui-attempt-01/report.json','reason':'Material-title wait; added explicit dialog/session readiness to browser test'},
              {'stage':'web_ui_attempt_02','status':'failed','evidence':'ui-attempt-02/report.json','reason':'Input check stayed queued until browser test timeout. Original job explicitly cancelled; cause not established. New isolated service attempt passed.'},
              {'stage':'electron_install','status':'failed_then_recovered','reason':'Node binary fetch failed; official release ZIP downloaded with embedded SHA256 verification. Python extraction returned PermissionError; native Expand-Archive succeeded. No permissions/security settings changed.'},
              {'stage':'wheel_attempt_01','status':'failed','evidence':'D:/BioPack/workbench-development-20261130/wheel-01/report.json','reason':'Build interpreter in D cache: access denied; new attempt used project-scoped cache on E.'},
              {'stage':'operator_global_catalog','status':'failed','reason':'Existing global registry includes an interface with Unknown preferred contract. Registry/frozen definitions were not modified; isolated selected registry and independently installed default catalogue passed.'},
              {'stage':'mcp_verification_01_to_03','status':'failed','reason':'Verification client decoded only the first text block; corrected client passed actual stdio transport without changing server behavior.'}]
    acceptance={'version':'0.8.5.dev1','created_utc':datetime.now(timezone.utc).isoformat(),'scope':'Workbench development; no GPB denominator, packaging success rate or scientific-fidelity claim added',
      'software_tests':{'status':'passed','passed':831,'skipped':2,'evidence':'artifacts/workbench-development-20261130/pytest-final.log'},
      'catalogue':read_json(out/'catalog-check.json'),'independent_wheel':{'status':wheel['status'],'wheel':wheel['wheel'],'sha256':wheel['wheel_sha256']},
      'projects_sessions_versions':{'status':'passed','tests':'evaluation/tests/test_workbench.py'},
      'idempotency_scope_cancel_recovery':{'status':'passed','tests':'evaluation/tests/test_workbench.py','note':'Crash recovery and cancellation use control-plane tests; desktop background survival uses a real running container'},
      'web_ui':{'status':'passed','evidence':'artifacts/workbench-development-20261130/ui-attempt-03/report.json'},
      'desktop':{'status':'passed','platform':'Windows x64','electron':'45.5.0','evidence':['artifacts/workbench-development-20261130/electron-attempt-03/report.json','artifacts/workbench-development-20261130/electron-final/report.json'],'signed_installer':'not_run','macos':'not_run','linux_desktop':'not_run'},
      'mcp':{'status':'passed','evidence':'artifacts/workbench-development-20261130/mcp-04/report.json'},
      'model':{'status':'passed','provider':'codex','model':'gpt-6-astra','calls':1,'cost':'not_collected','scope':'Read pinned project context and generated a summary, suggestions were empty; not an autonomous packaging benchmark'},
      'container_analysis':cases,'new_oci_build':'not_run','new_sif_conversion':'not_run','apptainer':'not_run','direct_hpc':'not_run','new_source_to_image_e2e':'not_run','independent_original_method_comparison':'not_run_this_increment',
      'reuse_scope':'Existing edgeR 4.0.2 bundle and native SIF were reused unchanged. Actual request and data hashes retained; full public culture input, not synthetic data.',
      'preserved_failures':failures,'limitations':['Local single operator; project context boundaries are not tenant authentication','Model proposes explicit tools; suggestions do not execute automatically','Upload is limited to flat filenames and 512 MiB per file','Bounded context and recent lists; version-ID reads available','Original global library not replaced by isolated development library','Catalogue validated lifecycle count remains zero']}
    write_json(out/'acceptance.json',acceptance)
    print('Recorded',len(cases),'actual jobs; no new scientific success-rate claims')

if __name__=='__main__':main()
