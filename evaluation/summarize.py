"""Aggregate evidence without equating draft schemas, builds and scientific support."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import xml.etree.ElementTree as ET
from collections import defaultdict
from biopack.common import ROOT,read_json,write_json,catalog,tools_registry,sha256

def main():
    specs=catalog(); evidence=[]
    for path in sorted((ROOT/'artifacts/runs').glob('*/evidence.json')):
        for record in read_json(path): evidence.append(dict(record,evidence_file=path.relative_to(ROOT).as_posix()))
    builds=[dict(read_json(p),evidence_file=p.relative_to(ROOT).as_posix()) for p in sorted((ROOT/'artifacts').glob('build*/images.json'))]
    groups=defaultdict(dict)
    for e in evidence:
        if e['status']=='passed' and e['runtime']=='docker': groups[(e['contract_id'],e['request_sha256'])][e['tool']]=e
    substitution=[{'contract_id':c,'request_sha256':h,'tools':list(records),'status':'passed','data_kind':next(iter(records.values()))['data_kind'],'evidence':[r['output'] for r in records.values()]} for (c,h),records in groups.items() if len(records)>=2]
    report={'version':'0.1.0','overall_status':'not_run','overall_explanation':'Runnable partial engineering implementation; full user acceptance not achieved','catalogue':{'families':len({s['task_id'] for s in specs}),'profiles':len(specs),'validated':sum(s['lifecycle']=='validated' for s in specs),'draft':sum(s['lifecycle']=='draft' for s in specs),'content_rule_profiles':sum(bool(s['validators']['input']) for s in specs)},'contracts':[{'contract_id':s['contract_id'],'priority':s['priority'],'lifecycle':s['lifecycle'],'definition_gaps':s['definition_gaps'],'validation_gaps':s['validation_gaps'],'tools':[t['tool_id'] for t in tools_registry() if t['contract_id']==s['contract_id']]} for s in specs],'build_attempts':builds,'executions':evidence,'same_request_substitution':substitution,'direct_reference':{},'missing_requirements':[
      {'requirement':'All P0 profiles validated','status':'not_run','reason':'15 profiles have content rules; complete field-level contracts, targeted negative examples, workflow connection and lifecycle review remain incomplete'},
      {'requirement':'Five real-data scenarios','status':'not_run','reason':'Real scRNA and bulk RNA executed; scATAC published fixture provenance is incomplete; real paired RNA+ATAC and independent bulk ATAC not executed'},
      {'requirement':'Three real-data same-contract method pairs including ATAC','status':'not_run','reason':'Three interface substitution pairs may pass, but ATAC pair currently uses synthetic data and cannot satisfy real-data acceptance'},
      {'requirement':'Native SIF construction','status':'blocked','reason':'No Apptainer or SingularityCE converter available'},
      {'requirement':'Apptainer and SingularityCE scientific execution','status':'blocked','reason':'Runtime binaries unavailable; command builders have tests only'},
      {'requirement':'Two frozen unseen-method autonomous integrations','status':'not_run','reason':'General semantic discovery and generation/repair loop not implemented; no hidden holdout or frozen independent labels'},
      {'requirement':'New-task plugin registration demo','status':'not_run','reason':'Catalogue extension exists but content readers remain centralized'},
      {'requirement':'Controlled paper experiments and ablations','status':'not_run','reason':'Protocol designed; independently sampled source set, controls and denominators not measured'}
    ],'model_calls':0,'model_cost':None,'manual_intervention':'All adapters and semantic rules authored during development; not autonomous unseen-method successes','measurement_notes':'Local runs, synthetic tests, published fixtures, real subsets, image builds and per-runtime analyses are kept separate'}
    for name in ('direct-reference','direct-reference-linux','direct-reference-linux-r'):
        path=ROOT/f'artifacts/{name}.json'
        if path.exists(): report['direct_reference'][name]=read_json(path)
    xml=ROOT/'artifacts/tests-final.xml'
    if xml.exists():
        suite=ET.parse(xml).getroot().find('testsuite'); report['regression_tests']=dict(suite.attrib,evidence='artifacts/tests-final.xml')
    write_json(ROOT/'acceptance.json',report)
    report_md=['# Delivery status — 2026-11-23','', 'This is a runnable partial implementation, not completion of the full requested system.','',f"Catalogue: 40 task families, {len(specs)} profiles, all draft; 15 profiles have executable content rules.",'','## Current scenario evidence','', '| Scenario | Executed work | Gap |','|---|---|---|','| scRNA | Real PBMC counts QC/normalization and two reference-transfer classifiers | Full profile lifecycle and independent label-accuracy benchmark |','| scATAC | Published Signac fragment fixture counting/QC; synthetic TF-IDF, SVD/NMF replacement | Verified real data, true peak FRiP/TSS, peak-calling chain |','| RNA+ATAC | Explicit pairing consistency and negative-case validation | Real paired data and joint representation adapter |','| bulk RNA | Real pasilla counts; PyDESeq2 and edgeR with biological replicate design | Full-scale validation, paired/covariate profiles |','| bulk ATAC | Interface and differential adapter registration | Independent real bulk ATAC samples and complete execution |','','## Exact-request substitution','']
    report_md += [f"- `{s['contract_id']}`: {', '.join(s['tools'])}; {s['data_kind']}; SHA256 `{s['request_sha256']}`" for s in substitution]
    report_md += ['','See acceptance.json for every execution, build attempt, image ID, source request hash, failure and unfulfilled criterion. See artifacts/development-interventions.json for engineering changes. Cost and uncollected measurements remain null.']
    (ROOT/'docs/delivery-status.md').write_text('\n'.join(report_md)+'\n',encoding='utf-8')
    print(report['catalogue']); print('execution attempts',len(evidence),'substitution contracts',len(substitution))
if __name__=='__main__': main()
