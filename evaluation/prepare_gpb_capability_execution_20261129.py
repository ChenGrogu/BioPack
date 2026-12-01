"""Freeze the user-selected cohort and first complete-workflow case, without outcomes."""
from pathlib import Path
import copy
import csv
from datetime import datetime, timezone
import hashlib
import json
import shutil
import sys
import urllib.request
import yaml

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'artifacts/gpb-capability-execution-20261129'
CANDIDATE=ROOT/'.development/gpb-0.8.4rc4'
sys.path.insert(0,str(CANDIDATE))
import os
os.environ['BIOPACK_ROOT']=str(CANDIDATE)
from biopack.common import sha256,write_json,require
from biopack.interfaces.registry import interface_scope
from biopack.validation import validate_inputs


def main():
    OUT.mkdir(exist_ok=False)
    prior=ROOT/'artifacts/gpb-capability-design-20261129-v2/candidate-methods.tsv'
    with prior.open(encoding='utf-8-sig',newline='') as f: methods=list(csv.DictReader(f,delimiter='\t'))
    assert len(methods)==17 and len({r['catalog_method_id'] for r in methods})==17
    for r in methods:
        r.update(status='not_run',prior_evidence=r.pop('readiness'),packaging_seconds=None,analysis_seconds=None,
                 automatic_success=None,final_runnable=None)
    cohort=dict(status='selection_fixed_workflows_being_qualified',created_utc=datetime.now(timezone.utc).isoformat(),
        user_plan='docs/gpb-capability-study-20261129.md',user_plan_sha256=sha256(ROOT/'docs/gpb-capability-study-20261129.md'),
        candidate_table_sha256=sha256(prior),selected_families=17,groups=7,omics_scenarios=6,methods=methods,
        papers=[dict(id='recent_sma_organoids',doi='10.1038/s41467-025-67725-1',year=2026,status='not_run_expanded_workflow'),
                dict(id='historical_covid19_ms1',doi='10.1038/s41591-020-0868-6',year=2020,status='not_run')],
        policy=dict(replace_failed_methods=False,human_baseline=False,new_generic_agent_comparison=False,
            original_algorithm_accuracy_as_primary_endpoint=False,source_selection_precedes_new_outcomes=True,
            historical_runs_are_new_automatic_success=False,shared_image_is_multiple_builds=False),
        primary_outputs=['usable_workflow','packaging_wall_seconds','analysis_wall_seconds','automatic_passed_over_17','final_runnable_over_17'],
        timing_definition='Packaging begins at source submission and ends after deliverable validation; prebuilt base and asset preparation reported separately. Analysis is timed per runtime from launch through validated outputs. Missing time stays null.',
        limits='A selected family is not an independent dataset; runtimes/retries do not increase method denominators. New fixed selection follows prior development exposure, not an unseen-method claim.',
        publication_sequence=['complete_selected_runs_and_preserve_failures','consolidate_code_images_and_attempt_records','draw_figures_2_and_3','write_submission_manuscript'])
    write_json(OUT/'cohort.json',cohort)
    case=OUT/'scanpy-selection-01';case.mkdir()
    cid='cell_clustering/rna_counts_graph@1.0.0'
    props={
        'target_sum':{'type':'number','minimum':1},'n_top_genes':{'type':'integer','minimum':100},
        'n_pcs':{'type':'integer','minimum':2},'n_neighbors':{'type':'integer','minimum':2},
        'resolution':{'type':'number','exclusiveMinimum':0},'umap_min_dist':{'type':'number','minimum':0,'maximum':1},
        'max_scale_value':{'type':'number','minimum':1},'n_markers':{'type':'integer','minimum':1}}
    definition=dict(contract_id=cid,name='RNA counts to graph-based cell partition',domains=['scrna'],
        goal='Analyze an already source-filtered raw RNA count matrix through QC, normalization, variable features, embedding, neighborhood graph and cell partition. Preserve all input object IDs. Parameters declare preprocessing; one common workflow, not a method-specific function interface.',
        inputs=[dict(role='matrix',type='rna_count_matrix')],
        parameters=dict(type='object',properties=props,required=list(props),additionalProperties=False),
        output=dict(format='tsv',semantic_type='cell_partition_with_qc',filename='clusters.tsv',obs='matrix.obs',unit='cluster_label_and_count_qc',identity_column='object_id',
            columns={'object_id':{'type':'string','minLength':1},'cluster':{'type':'string','minLength':1},'total_counts':{'type':'number','minimum':0},'n_genes_by_counts':{'type':'integer','minimum':0}}),
        checks=[],basis=['https://scanpy.readthedocs.io/en/1.11.x/tutorials/basics/clustering.html'],
        limitations=['Input is already source-filtered; no claim of FASTQ analysis, cell-type annotation or donor-level differential expression.',
                    'Common core is a partition with QC; method-specific supplementary embeddings/markers remain labelled. This definition is draft, not a lifecycle promotion.'])
    interfaces=dict(version='1.0.0',mode='custom',description='One complete mainstream count-to-clusters workflow; preserve all source-filtered cells.',contracts=[definition],preferred_contracts=[cid])
    write_json(case/'interfaces.json',interfaces)
    source_base=Path('D:/BioPack/formal-study-20261125/application-full-selection-01')
    parent=json.loads((source_base/'protocol.json').read_text());requests=[];receipts=[]
    params=dict(target_sum=10000,n_top_genes=2000,n_pcs=50,n_neighbors=15,resolution=1.0,umap_min_dist=0.5,max_scale_value=10.0,n_markers=20)
    with interface_scope(interfaces):
        for i,d in enumerate(parent['datasets']):
            folder=case/'inputs'/d['id'];folder.mkdir(parents=True)
            src=Path(d['path']);require(sha256(src)==d['sha256'],'E_CHECKSUM','Full real data changed')
            dst=folder/'counts.h5ad';shutil.copyfile(src,dst);require(sha256(dst)==d['sha256'],'E_CHECKSUM','Input copy differs')
            req=json.loads((source_base/f'data/qc-{i}.json').read_text());req['contract_id']=cid
            req['inputs']['matrix']['path']='counts.h5ad';req['parameters']=params
            req['execution']=dict(seed=17,cpus=4,memory_mb=16384,timeout_seconds=1800,network=False)
            rp=folder/'request.json';write_json(rp,req);_,loaded=validate_inputs(req,folder);del loaded
            requests.append(str(rp));receipts.append(dict(**d,copied_path=str(dst),request=str(rp),request_sha256=sha256(rp),unchanged_source_bytes=True))
    url='https://api.github.com/repos/scverse/scanpy/git/ref/tags/1.11.2'
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'BioPack'}),timeout=45) as r: tag=json.load(r)
    write_json(case/'source-tag.json',tag);commit=tag['object']['sha']
    if tag['object']['type']=='tag':
        with urllib.request.urlopen(urllib.request.Request(tag['object']['url'],headers={'User-Agent':'BioPack'}),timeout=45) as r: annotated=json.load(r)
        write_json(case/'annotated-tag.json',annotated);commit=annotated['object']['sha']
    goal='''Package exactly one mainstream Scanpy 1.11.2 counts-to-clusters workflow as one method capability. Use the supplied custom standard interface. Input is already source-filtered full real counts, no additional cell or feature subsampling. Preserve all cells and original gene IDs. Use exact Scanpy 1.11.2 and igraph 0.11.9; use the documented igraph Leiden flavor, not an alternative algorithm. All original analysis operations must call Scanpy.
Required workflow: select the declared raw count layer; preserve it as layers["counts"]. Clear inherited obsm/obsp/uns analysis state. calculate_qc_metrics(percent_top=None,log1p=False). normalize_total(target_sum parameter), log1p, highly_variable_genes(flavor="seurat",n_top_genes parameter,subset=False). On a copy of only selected HVGs, scale(zero_center=True,max_value parameter) and pp.pca(n_comps=n_pcs,svd_solver="arpack",random_state=execution.seed). Transfer X_pca back to the full normalized feature object, then neighbors(n_neighbors,n_pcs,use_rep="X_pca",method="umap",metric="euclidean",random_state=seed), tl.leiden(flavor="igraph",directed=False,n_iterations=2,use_weights=True,resolution parameter,key_added="leiden",random_state=seed), tl.umap(min_dist parameter,spread=1.0,init_pos="spectral",random_state=seed), rank_genes_groups(groupby="leiden",method="wilcoxon",reference="rest",use_raw=False,n_genes=n_markers,pts=True,tie_correct=False,corr_method="benjamini-hochberg"). Use one algorithm and BLAS/Numba worker, preserving execution.cpus as a resource cap, not requiring it to equal one.
Core clusters.tsv uses the exact interface columns and all input object IDs in order. Also deliver analysis.h5ad with all original cells and genes, normalized log1p X, unchanged sparse raw counts layer, highly_variable mask, X_pca, X_umap, connectivities, distances and leiden labels. Deliver markers.tsv columns cluster,rank,gene,score,logfoldchanges,pvals,pvals_adj using native rank_genes_groups outputs; rank is 1-based within cluster. These supplementary outputs are checked independently and must not be fabricated. Parameter values and seeds come from the request. Do not expose each internal function as another user method or produce additional capabilities. No internet during analysis. No manually supplied adapter is available.'''
    sources=dict(sources=[dict(id='scanpy_1112',kind='repository',url='https://github.com/scverse/scanpy',revision=commit)],
        goal=goal,target=dict(os='linux',architecture='amd64',device='cpu',offline=True),follow_paper_repositories=False,validation_requests={cid:requests})
    (case/'sources.yaml').write_text(yaml.safe_dump(sources,sort_keys=False,allow_unicode=True),encoding='utf-8')
    cfg=dict(model=dict(provider='codex',model='gpt-6-astra',codex_transport='https',max_calls=12,timeout_seconds=600,max_prompt_chars=500000,
                        max_total_input_tokens=600000,max_total_output_tokens=50000,max_wall_seconds=7200),
        interfaces=interfaces,base_image='biopack/capability-scanpy-base:1.11.2-01',environment_reuse='off',shared_images='compatible',python_environment='inherited',
        max_repairs=3,build_timeout_seconds=1800,minimum_build_free_bytes=4*1024**3,export=True,register=False,
        sif_builder_image='sha256:12b1b490beaba0ecbd7dc8fdac17af0f9eb5d027a6717af66198b4a0fb83b6d1',sif_tmpfs_mb=4096)
    (case/'config.yaml').write_text(yaml.safe_dump(cfg,sort_keys=False),encoding='utf-8')
    write_json(case/'inputs.json',dict(datasets=receipts,arbitrary_subsampling=False,biological_data='complete_declared_source_filtered_public_captures'))
    frozen={}
    for name in ('biopack','task_specs','data_types','taxonomy','extensions','interfaces'):
        for path in (CANDIDATE/name).rglob('*'):
            if path.is_file() and path.suffix in ('.py','.R','.json','.yaml','.yml') and '__pycache__' not in path.parts:frozen[str(path)]=sha256(path)
    for path in [Path(__file__),ROOT/'evaluation/gpb_capability_scanpy_reference.py',ROOT/'evaluation/run_gpb_capability_scanpy_20261129.py',ROOT/'evaluation/budget_model.py',CANDIDATE/'evaluation/budget_model.py',ROOT/'artifacts/gpb-prospective-20261129/selection-01/manifest.json',CANDIDATE/'docs/output-semantics.md',OUT/'cohort.json',*case.rglob('*')]:
        if path.is_file():frozen[str(path)]=sha256(path)
    lock=dict(status='frozen_before_generation',created_utc=datetime.now(timezone.utc).isoformat(),controller=str(CANDIDATE),files=frozen,
        family='Scanpy',version='1.11.2',commit=commit,contract_id=cid,requests=requests,
        selection='Previously exposed family; expanded mainstream workflow, not unseen-method evidence',
        base_preparation='Reuse measured core c080cf...; add pinned igraph 0.11.9. Preparation timed separately from source-to-delivery.',
        comparator=dict(float_rtol=1e-5,float_atol=1e-6,counts='exact',object_feature_order='exact',cluster_adjusted_rand=1.0,markers='same ranked gene IDs and allclose native statistics'),
        required_supplementary_outputs=['analysis.h5ad','markers.tsv'],runtimes=['docker','singularity_helper'],human_adapter_edits_allowed=False,
        limitations=['The remaining 16 family cases require per-workflow qualification before execution; selection fixed here does not imply all cases have runnable inputs.'])
    write_json(case/'lock.json',lock)
    print(json.dumps(dict(status='selection_and_scanpy_case_frozen',families=17,full_input_cells=[r['shape'][0] for r in receipts],source_commit=commit),ensure_ascii=False))


if __name__=='__main__':main()
