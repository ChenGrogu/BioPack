"""Summarize observed attempts without overwriting the failed attempt records."""
from pathlib import Path
import csv
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import anndata as ad
import numpy as np
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.arena import verify
from atac_round import protocol,ROOT_RUN

root=ROOT_RUN;p=protocol(root)
docker=read_json(root/'docker-attempt-01/report.json')
reference=read_json(root/'reference-accepted-02.json')
sif=read_json(root/'sif-attempt-01/report.json')
standalone=read_json(root/'standalone-check-01/report.json')
require(all(r['status']=='passed' for r in (docker,reference,sif,standalone)),'E_ACCEPTANCE','Some required analyses are incomplete')
require(len(docker['runs'])==4 and len(reference['runs'])==4 and len(sif['runs'])==8
        and len(standalone['runs'])==2,'E_ACCEPTANCE','Execution denominator differs')
for runtime in ('apptainer','singularity'):
    require(sum(r['runtime']==runtime and r['status']=='passed' for r in sif['runs'])==4,
            'E_ACCEPTANCE','Missing runtime evidence')
for name in ('reference-compat-01','reference-compat-02'):verify(read_json(root/name/'protocol.json'))
requests=[]
for request in map(Path,p['datasets']):
    q=read_json(request);key=request.parent.name
    rows=[r for r in docker['runs']+sif['runs'] if r['dataset']==key]
    hashes={r['request_sha256'] for r in rows};require(hashes=={sha256(request)},'E_ACCEPTANCE','Requests were not byte identical')
    for row in rows:
        provenance=read_json(Path(row['output'])/'provenance.json')
        require(provenance['request_sha256']==sha256(request),'E_ACCEPTANCE','Executed request identity differs')
        require(provenance['inputs']['matrix']['sha256']==q['inputs']['matrix']['sha256'],'E_ACCEPTANCE','Executed matrix differs')
    requests.append({'dataset':key,'request_sha256':sha256(request),'input_sha256':q['inputs']['matrix']['sha256'],
        'shape':[128,4000],'methods':sorted({r['tool'] for r in rows}),'runtime_executions':len(rows),'status':'passed'})
sensitivity=[]
for tool in p['tools']:
    paths=[Path(r['output'])/'embedding.h5ad' for r in docker['runs'] if r['tool']==tool['tool_id']]
    x,y=[ad.read_h5ad(q).X for q in paths]
    require(not np.allclose(x,y,rtol=1e-8,atol=1e-10),'E_ACCEPTANCE','Two distinct data inputs returned identical coordinates')
    sensitivity.append({'tool':tool['tool_id'],'distinct_input_outputs':'different','status':'passed'})
builds=[{'attempt':f'build-{i:02d}',**read_json(root/f'build-{i:02d}/receipt.json')} for i in (1,2)]
artifacts=read_json(root/'delivery/image-artifacts.json')
for role in ('docker_archive','sif'):
    item=artifacts[role];require(item['status']=='passed' and sha256(root/'delivery'/item['path'])==item['sha256'],'E_ACCEPTANCE','Image artifact differs')
result={'version':'1.0.0','date':'2026-11-25','timezone':'Asia/Shanghai','status':'passed',
 'scope':'Two real small datasets, two developer-authored ATAC workflows, one seed, same-request technical interchangeability; not a biological ranking or full package/whole-paper reproduction',
 'contract_id':p['tools'][0]['contract_id'],'profile_lifecycle':'draft','engineering':read_json(root/'engineering-checks.json'),
 'classification':{'status':'developer_verified','evidence':'classification.json','fully_automatic':False},
 'sources':[t['source'] for t in p['tools']],'methods':[{'tool':t['tool_id'],'version':t['version'],'entrypoint':t['original_entrypoint']} for t in p['tools']],
 'data':{'kind':'public_real_small_subsets','datasets':2,'independent_biological_replicates_claimed':False,'source_receipts':'downloads/get-receipts.json','preparation':'preparation-protocol.json','sampling_seed':1729,'analysis_seed':17},
 'build_attempts':builds,'image_id':p['image_id'],'artifacts':artifacts,
 'analysis':{'docker':{'status':'passed','planned':4,'passed':4,'report':'docker-attempt-01/report.json'},
   'independent_original_comparison':{'status':'passed','unique_cases':4,'passed':4,'reference_process_attempts':8,'failed_process_attempts':4,'maximum_normalized_gram_error':max(r['comparison']['normalized_gram_error'] for r in reference['runs']),'tolerance':1e-5,'report':'reference-accepted-02.json','scope':'same pinned environment; original native calls with independent serialization; sign/rotation/global-scale invariant'},
   'apptainer':{'status':'passed','planned':4,'passed':4,'report':'sif-attempt-01/report.json'},
   'singularity':{'status':'passed','planned':4,'passed':4,'report':'sif-attempt-01/report.json'},
   'standalone_docker':{'status':'passed','planned':2,'passed':2,'report':'standalone-check-01/report.json'},
   'direct_host_hpc':'not_run','fresh_daemon_cold_load':'not_run','scope':'SIF runtimes inside non-root offline Docker Linux helpers; standalone uses already present immutable Docker image'},
 'same_request_substitution':requests,'input_sensitivity':sensitivity,
 'failure_records':['discovery-attempts.json','environment-resolution-01/runtime.log','build-01/receipt.json','reference-attempt-01/report.json','reference-compat-01/report.json'],
 'manual_interventions':['Source selection and developer-written interface/adapters/reference scripts','Compiler installation for build metadata','Python -I to isolate nested package metadata','New reference attempts: exact CSR ordering and int32-to-float64 conversion; original scripts and failures retained'],
 'frozen_original_files_unchanged':True,'human_preparation_seconds':None,'peak_memory_bytes':None,'model_calls':0,'monetary_cost':None,
 'not_measured':['biological accuracy','large-scale performance','multiple seeds','formal held-out automatic onboarding','system baselines/ablations'],
 'next_work':['independent labeled ATAC data and predeclared accuracy metrics','RNA+ATAC paired real-data development','real bulk ATAC sample-level comparisons'],
 'protocol_sha256':sha256(root/'analysis-protocol.json'),'runtime_versions':read_json(root/'runtime-versions.json')}
write_json(root/'acceptance.json',result)
with (root/'execution-summary.tsv').open('w',encoding='utf8',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=['stage','dataset','tool','runtime','status','elapsed_seconds'],delimiter='\t');writer.writeheader()
    for stage,rows in [('docker',docker['runs']),('reference-original',read_json(root/'reference-attempt-01/report.json')['runs']),
                       ('reference-compat-01',read_json(root/'reference-compat-01/report.json')['runs']),
                       ('reference-compat-02',read_json(root/'reference-compat-02/report.json')['runs']),
                       ('sif',sif['runs']),('standalone',standalone['runs'])]:
        for row in rows:writer.writerow({'stage':stage,**{k:row.get(k,'') for k in writer.fieldnames if k!='stage'}})
print({'status':result['status'],'scientific_execution_passed':18,'reference_execution_failures_preserved':4,
       'build_attempts':len(builds),'same_request_datasets':len(requests)})
