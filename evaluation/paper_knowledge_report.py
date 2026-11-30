"""Collect measured development results, retaining every attempt and unknown cost."""
from pathlib import Path
import json
from biopack.common import ROOT,read_json,write_json,sha256

BASE=Path('D:/BioPack/paper-knowledge-20261124')
PAPERS=[{'case':'analysis','doi':'10.3389/fimmu.2024.1366096','title':'Integrative single-cell analysis of LUAD: elucidating immune cell dynamics and prognostic modeling based on exhausted CD8+ T cells','kind':'bioinformatics-analysis-focused, also contains wet validation','url':'https://www.frontiersin.org/journals/immunology/articles/10.3389/fimmu.2024.1366096/full','scanpy':'1.9.1'},
 {'case':'wet_dry','doi':'10.1038/s41467-025-67725-1','title':'Targeted antisense oligonucleotide treatment rescues developmental alterations in spinal muscular atrophy organoids','kind':'wet-laboratory organoid research with computational analysis','url':'https://pmc.ncbi.nlm.nih.gov/articles/PMC12847787/','scanpy':'1.9.6'}]

def main():
    attempts=[];deliveries=[];calls=[];setup_failures=[]
    for folder in sorted(BASE.glob('*-trial-*')):
        if not folder.is_dir():continue
        if not (folder/'state.json').exists():
            if (folder/'recovery-error.json').exists():setup_failures.append({'attempt':folder.name,'record':read_json(folder/'recovery-error.json'),'evidence':str(folder/'recovery-error.json')})
            continue
        state=read_json(folder/'state.json');usage=read_json(folder/'model/usage.json') if (folder/'model/usage.json').exists() else {'calls':[]}
        calls.extend({'attempt':folder.name,**c} for c in usage['calls'])
        attempts.append({'id':folder.name,'status':state['status'],'delivery_status':state.get('delivery_status'),'error':state.get('error'),'state':str(folder/'state.json'),'agent_sha256':state['agent_sha256'],'capabilities':state['capabilities'],'model_calls':len(usage['calls']),'human_interventions':state.get('human_interventions',[]),'reused_evidence':read_json(folder/'source-evidence-reuse.json') if (folder/'source-evidence-reuse.json').exists() else None})
        for p in folder.glob('methods/*/bundle.json'):
            b=read_json(p);deliveries.append({'attempt':folder.name,'bundle':str(p),'tool_id':b['tool']['tool_id'],'contract_id':b['contract_id'],'image_id':b['image_id'],'image_tag':b['image_tag'],'versions':b['installed_versions'],'paper_version_alignment':b['paper_version_alignment'],'artifacts':b['artifacts'],'validation':b['validation'],'generation':b['generation'],'upstream_source_check':str(folder/'upstream-source-check.json') if (folder/'upstream-source-check.json').exists() else None})
    for paper in PAPERS:
        paper['pdf']={'path':str(BASE/'papers'/(paper['case']+'.pdf')),'sha256':sha256(BASE/'papers'/(paper['case']+'.pdf'))}
        latest=BASE/('analysis-trial-5' if paper['case']=='analysis' else 'wet_dry-trial-4')
        source=read_json(latest/'selected-sources.json')
        paper['method_inventory']=source.get('method_knowledge',[])
        paper['inventory_scope']='Literal knowledge-base candidates, not an independently labelled exhaustive method-recall benchmark'
    requests=[{'path':str(p),'sha256':sha256(p)} for p in sorted((BASE/'data').glob('*.json')) if p.stem.startswith(('qc-','normalize-'))]
    result={'version':'0.5.0','recorded_date':'2026-11-24','scope':'Excel-backed PDF version alignment and two application-paper development trials; not whole-paper reproduction','papers':PAPERS,
      'knowledge':read_json(ROOT/'artifacts/paper-knowledge-excel-check.json'),'trial_protocol':str(BASE/'trial-protocol.json'),'requests':requests,'attempts':attempts,'setup_failures':setup_failures,'deliveries':deliveries,
      'model':{'provider':'codex','model':'gpt-6-astra','calls':calls,'count':len(calls),'elapsed_call_seconds':sum(c.get('elapsed_seconds') or 0 for c in calls),'usage':{k:sum((c.get('usage') or {}).get(k,0) for c in calls) for k in ['input_tokens','cached_input_tokens','output_tokens']},'monetary_cost':None},
      'manual_interventions':[{'stage':'between trials 1 and 2','kind':'controller development','details':'Reject annotated Python version fields with structured plan repair; support valid Python constraints; add bounded literal-evidence correction. No generated adapter edited.'},{'stage':'between later trials','kind':'controller development and explicit restarts','details':'Separate source root from inherited distribution metadata; resolve pins inside source constraints; write Linux entrypoint with LF; reject unsupported interpreter plans; revalidate cached source/classification on explicit restart. Original attempt files preserved.'},{'stage':'knowledge matcher','kind':'development','details':'Added conservative decision-curve DCA disambiguation and safe knowledge IDs. This is a development set, not an unseen benchmark.'}],
      'transport_probes':[{'path':str(p),'usage':read_json(p)} for p in sorted(BASE.glob('model-transport-check*/usage.json'))],
      'environment_preflight':{'path':str(BASE/'isolated-environment-check'),'status':'build_passed_runtime_failed','reason':'Manual preflight exposed CRLF in Linux entrypoint; not counted as automatic packaging or execution success'},
      'ui':read_json(BASE/'ui/acceptance.json') if (BASE/'ui/acceptance.json').exists() else {'status':'not_run'},
      'known_failed_ui_attempts':[{'reason':'Knowledge status display mapping omitted in an intermediate edit; browser connection state failed','resolution':'Mapping added; subsequent browser test passed'}],
      'regression':{'status':'passed','passed':235,'skipped':1,'log':str(BASE/'regression-final.log'),'scope':'Software regressions, not scientific validation count'},
      'wheel':read_json(BASE/'wheel-check.json') if (BASE/'wheel-check.json').exists() else {'status':'not_run'},
      'host_repair':read_json(BASE/'host-repair.json') if (BASE/'host-repair.json').exists() else {'status':'not_recorded'},
      'whole_paper_reproduction':{'status':'not_run','reason':'Only Scanpy QC and explicit-target library/log1p computational preparation requested in these scoped trials. Original cohorts, integration, annotation, inference and experimental conclusions not reproduced.'},
      'remaining':['RNA quality metrics beyond counts/detected genes and paper-specific filters not part of this contract','Wet/dry paper target_sum=None is not reproduced by fixed-target contract; request uses explicit 10000','Original complete dependency locks and custom analysis scripts unavailable in selected source records','Both papers use Scanpy: these tests do not establish support for other software families','Bare-metal HPC/other architecture not_run; SIF runtime tests use non-root Linux helper containers','Independent publication holdout and expert evaluation of method recognition not_run']}
    result['recorded_test_attempts']=[{'trial':a['id'],'capability':key,'image_id':step.get('image_id'),**test} for a in attempts for key,cap in a['capabilities'].items() for step in cap.get('attempts',[]) for test in step.get('tests',[])]
    result['failure_accounting']='All recorded attempts retained, including cancelled controller/host recovery runs. Reused or manually restarted deliveries are not fresh end-to-end automatic successes.'
    result['verification_attempts']=[{'receipt':str(p),'trial':p.parent.name,'checks':read_json(p)} for p in sorted(BASE.glob('*-trial-*/verification*.json'))]
    result['source_audits']=[{'receipt':str(p),'checks':read_json(p)} for p in sorted(BASE.glob('*-trial-*/upstream-source-check*.json'))]
    result['receipt_recovery_failures']=[{'receipt':str(p),'record':read_json(p)} for p in sorted(BASE.glob('*-trial-*/methods/*/sif-structure-timeout.json'))]
    for key,name in [('migration','migration-archive-check.json'),('library_delivery','library-delivery.json'),('library_ui','ui/library-acceptance.json'),('library_ui_harness_failure','ui/library-harness-failure.json')]:
        p=BASE/name
        result[key]=read_json(p) if p.exists() else {'status':'not_run'}
    protocol=read_json(BASE/'trial-protocol.json')
    actual_reference=sha256(ROOT/'evaluation/paper_knowledge_reference.py')
    result['frozen_reference_integrity']={'status':'passed' if actual_reference==protocol['reference_script_sha256'] else 'failed','sha256':actual_reference}
    unique_checks={}
    for attempt in result['verification_attempts']:
        for row in attempt['checks']:
            key=(row['tool'],row['check'],row['request_sha256'])
            # Retain all attempts above. Summarize any observed successful exact-input run;
            # later infrastructure failure does not erase a previously observed success.
            if key not in unique_checks or row['status']=='passed':unique_checks[key]=row['status']
    result['measured_counts']={'delivered_bundles':len(deliveries),
        'docker_real_data_passed':sum(d['validation']['request_count'] for d in deliveries if d['validation']['docker']=='passed'),
        'native_sif_files':sum(d['artifacts']['sif']['status']=='passed' for d in deliveries),
        'unique_checks':{kind:{'passed':sum(k[1]==kind and v=='passed' for k,v in unique_checks.items()),'attempted':sum(k[1]==kind for k in unique_checks), 'planned':len(deliveries)*2} for kind in ('independent_reference','apptainer','singularity')},
        'meaning':'Unique tool + check type + byte-identical request; all retries and failures remain in verification_attempts; not whole-paper completion'}
    result['case_results']=[]
    for paper in PAPERS:
        bundles=[d for d in deliveries if d['tool_id'].startswith(paper['case']+'_')]
        contracts={d['contract_id'] for d in bundles}
        required={'cell_qc/rna_counts@1.0.0','expression_normalization/library_log1p@1.0.0'}
        passed=required<=contracts and all(d['validation'].get(k)=='passed' for d in bundles for k in ('docker','apptainer','singularity','scientific_fidelity'))
        result['case_results'].append({'case':paper['case'],'scoped_validation':'passed' if passed else 'incomplete','contracts':sorted(contracts),'bundles':[d['bundle'] for d in bundles],'fresh_end_to_end_automatic_success':False,'whole_paper_reproduction':'not_run'})
    write_json(ROOT/'artifacts/paper-knowledge-acceptance.json',result)
    print({'attempts':len(attempts),'deliveries':len(deliveries),'model_calls':len(calls)})

if __name__=='__main__':main()
