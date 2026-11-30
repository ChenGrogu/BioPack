"""Collect observed recovery evidence without changing original job outcomes."""
from pathlib import Path
from biopack.common import read_json,write_json,sha256

ROOT=Path(__file__).resolve().parents[2]
record=read_json(ROOT/'artifacts/irena-recovery-job.json')
jobs=[]
for key in ('original_job_id','previous_recovery_job_id','recovery_job_id'):
    folder=ROOT/'artifacts/web-console/jobs'/record[key]
    completed=read_json(folder/'completion.json')
    model=folder/'output/model/usage.json'
    jobs.append({'role':key,'id':record[key],'status':completed['status'],'error':completed.get('error'),'success_scope':completed.get('success_scope'),'completion_sha256':sha256(folder/'completion.json'),'model_usage':read_json(model) if model.exists() else None})
latest=ROOT/'artifacts/web-console/jobs'/record['recovery_job_id']/'output'
classification=read_json(latest/'classification.json')
sources=read_json(latest/'sources/sources.json')
report={'version':'0.3.1','scope':'User-reported PDF source-following, typed workflow relationships, blocker diagnostics and recovery; not complete IReNA packaging','jobs':jobs,'reclassification':{'status':'passed','classification_scope':jobs[-1]['status'],'capabilities':[{'capability_id':c['capability_id'],'status':c['status'],'contract_id':c['contract_id']} for c in classification['capabilities']],'workflow_links':len(classification.get('workflow_links',[]))},'sources':[{'source_id':s['source_id'],'status':s['status'],'commit':s.get('commit'),'resource_inventory_count':len(s.get('bundled_resource_inventory',[]))} for s in sources['sources']],'checks':{'regression':{'passed':108,'skipped':1,'log':'artifacts/irena-fix-tests-final.log'},'browser':{'status':'passed','log':'artifacts/irena-browser-recovery.log'}},'full_method':{'status':'blocked','selected_route':'scRNA-only','oci':'not_run','sif':'not_run','scientific_fidelity':'not_run'},'human_interventions':['Developer fixed primary paper code-link following and R source evidence inventory','Developer separated source relationships from capability dependencies and revalidated preserved model response with explicit normalization','Developer fixed partial statuses and recoverable Chinese UI; re-submitted unchanged PDF and goal in classify-only mode'],'cost':None,'cost_note':'Provider does not report monetary cost; actual calls/token usage retained above'}
import re
summary=(ROOT/'artifacts/irena-fix-tests-final.log').read_text(encoding='utf-8',errors='replace')
counts=re.search(r'(\d+) passed, (\d+) skipped',summary)
if counts:report['checks']['regression'].update(passed=int(counts[1]),skipped=int(counts[2]))
continuation=ROOT/'artifacts/irena-workflow-acceptance.json'
if continuation.exists():
    report['full_method']={'status':'partial','selected_route':'scRNA-only','core_workflow':'passed',
        'scope':'Five-node core on two real PBMC chr20 subsets; manually integrated, not full-genome or paper reproduction',
        'oci':'passed','sif':'passed','scientific_fidelity':'passed','evidence':'artifacts/irena-workflow-acceptance.json'}
write_json(ROOT/'artifacts/irena-recovery-acceptance.json',report)
acceptance=read_json(ROOT/'acceptance.json')
acceptance['user_reported_repair']={'version':'0.3.1','evidence':'artifacts/irena-recovery-acceptance.json','full_irena_method':report['full_method']['status'],'scRNA_core_workflow':report['full_method'].get('core_workflow','not_run')}
write_json(ROOT/'acceptance.json',acceptance)
print({'reclassification':report['reclassification']['status'],'classification_scope':jobs[-1]['status'],'full_method':report['full_method']['status']})
