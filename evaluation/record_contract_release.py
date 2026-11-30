"""Collect actual local development receipts; never infer scientific success."""
from pathlib import Path
import yaml
from biopack.common import ROOT, read_json, sha256, write_json


def main():
    base=Path('D:/BioPack/contract-planning-20261124')
    trials=[read_json(base/f'trial-{n}/acceptance.json') for n in (1,2)]
    ui=read_json(ROOT/'artifacts/contract-planning-ui/acceptance.json')
    wheel=base/'dist/biopack_rna_atac-0.7.0-py3-none-any.whl'
    calls=[c for t in trials for c in t['model_usage']['calls']]
    record={'version':'0.7.0','date':'2026-11-24','status':'partial',
      'scope':'Software feature release and actual development replay; not full-method scientific acceptance or a publication holdout',
      'implementation':{'status':'passed','evidence_retrieval':'version-filtered lexical; bounded source text; per-job scope',
          'relationships':'SQLite source/evidence/capability/contract/assets/environment/run/image records',
          'contract_plan':'grounded model interpretation with structural conflict and completeness checks',
          'preflight':'actual registered input validators before generation/reuse; frozen request/input checks during repairs',
          'definitions_resolved':81,'new_validated_scientific_contracts':0},
      'regression':{'status':'passed','full_suite':{'passed':285,'skipped':1,'elapsed_seconds':59.83,'command':'python -m pytest evaluation/tests -q'},
          'subsequent_affected_checks':{'passed':41,'elapsed_seconds':9.23,'reason':'CLI interface-configuration restoration',
              'command':'python -m pytest evaluation/tests/test_contract_planning.py evaluation/tests/test_interfaces.py -q'},
          'skip':'Pre-existing multimodal scientific acceptance; not promoted',
          'repaired_failures':['Scoped evidence endpoint initially passed a directory to a file-only path guard',
                               'Historical incomplete capability record omitted source_ids; index now preserves it without inventing relationships']},
      'development_trials':[{'path':str(base/f'trial-{i}'),'receipt_sha256':sha256(base/f'trial-{i}/acceptance.json'),**t} for i,t in enumerate(trials,1)],
      'model_summary':{'actual_calls':len(calls),'model':'gpt-6-astra','input_tokens':sum((c.get('usage') or {}).get('input_tokens',0) for c in calls),
          'output_tokens':sum((c.get('usage') or {}).get('output_tokens',0) for c in calls),'cost':None,'cost_status':'not_collected'},
      'web':{**ui,'origin':'actual development evidence imported without creating a runnable web job',
          'initial_failure':{'status':'failed','reason':'Long plan hash caused mobile overflow','width':390,'scroll_width':431},
          'fix':'Wrap long evidence identifiers; actual retest passed; existing job history retained'},
      'installed_wheel':{**read_json(base/'wheel-check/acceptance.json'),'path':str(wheel),'sha256':sha256(wheel),'size_bytes':wheel.stat().st_size},
      'contracts':[{'contract_id':'cell_qc/rna_counts@1.0.0','tool':'scanpy_rna_counts_qc','source_version':'1.9.1',
          'commit':'2e98705347ea484c36caa9ba10de1987b09081bf','mapping':'passed','input_preflight':'passed',
          'requests':2,'generation':'passed_syntax_and_dependency_checks_only','docker_build':'blocked','oci_image_id':None,
          'sif_build':'not_run','sif_sha256':None,'docker_execution':'blocked','apptainer_execution':'not_run','singularity_execution':'not_run',
          'scientific_fidelity':'not_run','evidence':str(base/'trial-2/acceptance.json')}],
      'runtime_probe':read_json(base/'trial-2/runtime-probe.json'),
      'manual_interventions':['Developer selected an existing development Scanpy QC case and two PBMC subsets',
          'After trial-1, developer added generic bounded retrieval; trial-2 therefore is a development rerun',
          'Developer fixed generic index/API/CLI/UI code and imported trial evidence for web inspection',
          'No generated adapter or frozen scientific schema was manually edited during either trial'],
      'remaining':['Docker storage recovery and new OCI/SIF build/execution','Independent original-method fidelity for generated adapter',
          'Actual transformation numerical invariants','Multi-function single-image automatic assembly',
          'Independent held-out methods, baselines and ablation experiments','Cross-job retrieval and expert recommendation evaluation']}
    write_json(ROOT/'artifacts/contract-planning-acceptance.json',record)
    main_record=read_json(ROOT/'acceptance.json')
    main_record['contract_planning_feature']={'version':'0.7.0','status':'partial','software':'passed',
        'development_mapping_preflight_generation':'passed','new_container_execution':'blocked','scientific_fidelity':'not_run',
        'evidence':'artifacts/contract-planning-acceptance.json','docs':'docs/contract-planning.md'}
    write_json(ROOT/'acceptance.json',main_record)
    # Concrete replay inputs, with original historical version and two unchanged requests.
    paper=Path('D:/BioPack/paper-knowledge-20261124/papers/analysis.pdf')
    report=read_json(base/'trial-2/selected-sources.json')
    assert sha256(paper)==report['sources'][0]['snapshot_sha256']
    manifest={'goal':'本轮只接入 Scanpy 1.9.1 RNA counts QC 与 min_counts/min_genes 筛选，保留原 filter_cells 调用，不声明复现全文。',
        'target':{'os':'linux','architecture':'amd64','device':'cpu','offline':True},
        'method_knowledge':{'enabled':False},'follow_paper_repositories':False,
        'sources':[{'id':'analysis_paper','kind':'pdf','path':str(paper)},
            {'id':'analysis_paper_kb_7ad2d9cee5','kind':'repository','url':'https://github.com/scverse/scanpy',
             'revision':'2e98705347ea484c36caa9ba10de1987b09081bf','transport':'archive',
             'include':['README.rst','pyproject.toml','scanpy/preprocessing/_simple.py','scanpy/preprocessing/_qc.py','scanpy/preprocessing/_normalization.py']}],
        'validation_requests':{'cell_qc/rna_counts@1.0.0':[r['path'] for r in trials[1]['requests']]}}
    manifest['sources'][1]['knowledge_match']=next(s['knowledge_match'] for s in report['sources'] if s['kind']=='repository')
    (base/'container-retest-sources.yaml').write_text(yaml.safe_dump(manifest,allow_unicode=True,sort_keys=False),encoding='utf8')
    config={'model':{'provider':'codex','model':'gpt-6-astra','codex_transport':'https','max_calls':6,'timeout_seconds':240},
            'python_environment':'isolated','max_repairs':2,'environment_reuse':'off','export':True,
            'interfaces':read_json(base/'trial-2/interface-configuration.json')}
    (base/'container-retest-config.yaml').write_text(yaml.safe_dump(config,allow_unicode=True,sort_keys=False),encoding='utf8')
    print({'status':record['status'],'model_calls':len(calls),'evidence':'artifacts/contract-planning-acceptance.json'})


if __name__=='__main__':main()
