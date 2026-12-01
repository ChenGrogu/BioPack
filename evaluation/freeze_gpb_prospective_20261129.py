"""Freeze four future attempts only after both original methods have real outputs."""
from datetime import datetime,timezone
from pathlib import Path
import copy
import json
import os
import random
import shutil
import sys
ORIGIN=Path(__file__).resolve().parents[1]
CONTROLLER=ORIGIN/'.development/gpb-prospective-084rc3'
sys.path.insert(0,str(CONTROLLER));os.environ['BIOPACK_ROOT']=str(CONTROLLER)
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack import process
from evaluation.experiment_freeze import freeze


def main():
    base=ORIGIN/'artifacts/gpb-prospective-20261129';selection=base/'selection-01'
    require(not selection.exists(),'E_OUTPUT_EXISTS','Never overwrite a frozen selection')
    environments={
        'glmgampoi':ORIGIN/'artifacts/gpb-core-completion-20261129/glmgampoi-native-environment-03/report.json',
        'pyscn':base/'pyscn-native-environment-02/report.json'}
    qualifications={
        'glmgampoi':ORIGIN/'artifacts/gpb-core-completion-20261129/glmgampoi-native-qualification-01',
        'pyscn':base/'pyscn-native-qualification-01'}
    for folder in qualifications.values():
        result=read_json(folder/'report.json')
        require(result['status']=='passed_native_feasibility' and len(result['runs'])==2,'E_PREREQUISITE','Both methods require two actual original inputs')
    require(ROOT==CONTROLLER,'E_CONTROLLER','Use the isolated tested candidate')
    selection.mkdir()
    old=read_json('D:/BioPack/formal-study-20261125/experiment-calibration-selection-04/manifest.json')
    manifest={k:copy.deepcopy(old[k]) for k in ('model','budgets','singularity_helper')}
    bounded=read_json('D:/BioPack/formal-study-20261125/bounded-sif-calibration-01/report.json')
    manifest['sif_builder_image']=bounded['builder_image_id']
    manifest['budgets'].update(max_wall_seconds=7200,max_total_input_tokens=600000,max_total_output_tokens=50000,max_calls=12,max_repairs=3,build_timeout_seconds=1800)
    manifest.update(stage='gpb_source_first_prospective_20261129',arms=['full','generic_agent'],cases=[],
        created_utc=datetime.now(timezone.utc).isoformat(),controller_version='0.8.4rc3',controller_root=str(ROOT),
        source_selection='Two task families without prewritten project adapters; all exploratory exclusions and source exposure retained',
        source_exposure='Developer inspected original sources and wrote independent original-method scripts before freeze; not unseen to developer or LLM pretraining',
        source_only_definition='No expected interface ID is sent to matching. Public workflow/parameter policy and measured base inventory supplied equally. This is not a zero-configuration reproduction of an entire paper.',
        environment_policy='Same measured native base per method in Full and Generic; warm environment adaptation comparison, not cold environment-recovery superiority',
        input_policy='Two complete existing real standardized inputs per method, immutable request bytes, no additional data sampling',
        scientific_parameter_policy='Same public native parameters as independently qualified originals, set before generation; no hidden parameter oracle',
        independent_curator_status='not_run_waiting_real_reviewer',human_reference_status='not_run_waiting_real_operators',
        runtime_scope='Dedicated Windows WSL Docker; native SingularityCE in non-root Linux Docker helper; direct HPC not_run',
        hidden_reference_files_not_to_expose_to_model=True,primary_results_changed=False,
        storage_policy='Release only byte-verified per-run input copies after container exit; preserve sources, outputs and failed work',
        model_cost=None,stop_policy='At most 12 calls/3 repairs/7200s per row. All four rows remain in denominator; no replacing methods after freeze.')
    file_checks={str(Path(__file__)):sha256(__file__)}
    for name in ('experiment_onboarding_prospective.py','experiment_supervisor_prospective.py','prospective_interfaces_20261129.py'):
        file_checks[str(ROOT/'evaluation'/name)]=sha256(ROOT/'evaluation'/name)
    shutil.copyfile(ORIGIN/'evaluation/gpb_pyscn_compare_20261129.py',ROOT/'evaluation/gpb_pyscn_compare_20261129.py')
    goals={
      'glmgampoi':'''Use the fixed glmGamPoi repository to perform bulk RNA differential expression on full raw integer read/fragment counts, independent biological samples, an additive categorical design and a numerator-minus-denominator contrast. Find the appropriate standard interface from the catalogue. The intended result is every supplied gene's native untruncated log2 fold change, F statistic, p value and BH adjusted p value. Public parameter policy: glm_gp size_factors="ratio", offset=0, overdispersion=TRUE, overdispersion_shrinkage=TRUE, ridge_penalty=0, do_cox_reid_adjustment=TRUE, subsample=FALSE, on_disk=FALSE; test_de max_lfc=Inf, pval_adjust_method="BH", n_max=Inf, sort_by=NULL. No added expression filtering. Condition baseline is the requested denominator; covariate levels are sorted, the numerator is compared against that denominator while preserving all modeled conditions. Use the request seed. Other package usages may be documented but only this main workflow is in this experimental delivery.''',
      'pyscn':'''Use the fixed PySingleCellNet repository to train on a labeled single-cell RNA reference and annotate a separate query. Both h5ad matrices contain measured library10000/natural-log1p expression with identical ordered gene symbols and explicit sample identity. No raw counts or query truth labels are supplied. Find the appropriate standard interface from the catalogue. Public parameter policy: preserve provided values; reference-only Scanpy seurat HVG2000, train_classifier groupby="label", n_top_genes=30, n_top_gene_pairs=40, n_trees=1000, n_rand=None, prop_other=0.5, n_comps=50, layer=None, build_graph=False, random_state=request seed; classify_anndata nrand=0, min_gene_overlap=1.0. Fix Python/NumPy seed and algorithm/BLAS threads to one. Return every query's native winning label and maximum RF class probability (score_kind pyscn_class_probability). The native synthetic "rand" profile class is not a supplied biological label: preserve it as unassigned with an empty label; do not force another reference label. Reject a reference containing the reserved "rand" label. Other graph/categorization workflows are excluded from this particular delivery.'''}
    with process.runtime_session():
        require(not process.check_output(['docker','ps','-q'],text=True,timeout=30).strip(),'E_ACTIVE_JOB','Wait for native calls before freeze')
        for method in ('glmgampoi','pyscn'):
            env=read_json(environments[method]);folder=qualifications[method];native=read_json(folder/'report.json')
            image=env['image_id']
            require(process.check_output(['docker','image','inspect',image,'--format','{{.Id}}'],text=True,timeout=30).strip()==image,'E_IMAGE','Native base absent')
            case=dict(id=method,family=method,contract_id='differential_expression/bulk_design_counts@1.0.0' if method=='glmgampoi' else 'cell_annotation/reference_transfer@2.0.0',
                base_image_id=image,source_report=str(base/(method+'-resolved-01')/'sources.json'),
                target=dict(os='linux',architecture='amd64',device='cpu',offline=True,python_environment='inherited'),
                interface_config={'version':'1.0.0','mode':'defaults','contracts':[]},
                runtime_job_root=str(base/'runtime-jobs'/method),requests=[],references=[])
            if method=='glmgampoi':
                case['base_inventory']={'R':'4.5.0','R_packages':(environments[method].parent/'installed.tsv').read_text(encoding='utf8')}
                case['comparator']=dict(kind='native_bulk',columns=dict(effect='lfc',statistic='f_statistic',pvalue='pval',padj='adj_pval'),files=[])
                case['version_checks']=[dict(argv=['Rscript','--vanilla','-e',"cat(as.character(packageVersion('glmGamPoi')))"],expected='1.18.0')]
            else:
                case['base_inventory']=read_json(environments[method].parent/'inventory.json')
                case['native_python_executable']='/usr/local/bin/python'
                case['comparator']=dict(kind='module',entrypoint='evaluation.gpb_pyscn_compare_20261129:compare',files=[str(ROOT/'evaluation/gpb_pyscn_compare_20261129.py')])
                case['version_checks']=[dict(argv=['python','-I','-c','import importlib.metadata as m;print(m.version("pySingleCellNet"))'],expected=env['measured_version']),
                    dict(argv=['python','-I','-c','import importlib.metadata as m,json;print(json.loads(m.distribution("pySingleCellNet").read_text("direct_url.json"))["vcs_info"]["commit_id"])'],expected=env['commit'])]
            case['goal']=goals[method]+'\nMeasured reusable environment (public metadata, not an input asset or reference answer):\n'+json.dumps(case['base_inventory'])
            for row in native['runs']:
                request=folder/'inputs'/row['dataset']/'request.json';case['requests'].append(str(request))
                require(sha256(request)==row['request_sha256'],'E_FROZEN','Native request changed')
                original=folder/'runs'/row['dataset']
                ref=selection/'references'/method/row['dataset'];ref.mkdir(parents=True)
                original_table=original/('native-result.tsv' if method=='glmgampoi' else 'reference.tsv')
                shutil.copyfile(original_table,ref/'reference.tsv')
                linked=[ref/'reference.tsv',original/'receipt.json',folder/'report.json',folder/'plan.json',environments[method],*list((folder/'code').iterdir())]
                case['references'].append(dict(path=str(ref),files={str(p):sha256(p) for p in linked if p.is_file()}))
            manifest['cases'].append(case)
    order=[dict(case=c,arm=a,status='not_run') for c in ('glmgampoi','pyscn') for a in manifest['arms']]
    random.Random(20261129).shuffle(order);manifest.update(execution_order=order,order_seed=20261129)
    # Additional evaluation files are bound by the reference list so the existing freezer verifies them.
    manifest['cases'][0]['references'][0]['files'].update(file_checks)
    write_json(selection/'manifest.json',manifest)
    result=freeze(selection/'manifest.json',selection/'lock.json')
    print(json.dumps(result),flush=True)


if __name__=='__main__':main()
