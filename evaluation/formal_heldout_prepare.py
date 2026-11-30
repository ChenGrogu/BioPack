"""Prepare the four prospective source-to-interface comparisons.

No adapters are written here. All arms get identical measured native base
environments. This isolates adaptation/validation from cold environment setup;
native environment construction and application-paper builds are separate data.
"""
import argparse
import copy
import json
from pathlib import Path
import random
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require
from evaluation.experiment_freeze import freeze

STUDY=Path('D:/BioPack/formal-study-20261125')
ARMS=['full','generic_agent','no_internal_semantic_checks']
FAMILIES=['scpred','limma_voom','pycistopic','macs3']
GOALS={
 'scpred': '''Package scPred1.9.2's complete reference-trained cell annotation workflow on the supplied already library10000/ln1p-normalized measured RNA. Use an assay data layer, not fabricated raw counts, and no repeat NormalizeData. Reference-only dispersion HVG2000, ScaleData, PCA50, getFeatureSpace with fdr sig=1, trainModel radial SVM with CV5, tuneLength3, ROC, center/scale, allowParallel FALSE; scPredict threshold0.55, Harmony max.iter.harmony20, recompute alignment TRUE. Use request seed, one algorithm/BLAS/OpenMP worker for deterministic comparison within the CPU limit. Return every query ID, native assigned/unassigned label (unassigned label is empty), native max class probability and score_kind scpred_class_probability. No query truth labels available. Other workflows are outside this case, not extra method families.''',
 'limma_voom': '''Package the pinned limma3.62.2 voom bulk RNA workflow: full supplied integer counts, edgeR TMM factors, native limma voom span0.5 normalize.method none, model matrix for the requested additive categorical covariates, the exact numerator-minus-denominator contrast, lmFit/contrasts.fit, eBayes trend FALSE and robust FALSE, native moderated t test and BH adjustment over all input genes. No further expression filtering. Preserve every feature and requested design, not a cell-cluster marker test. Keep native logFC,t,P.Value,adj.P.Val in their corresponding public fields. Other workflows are outside this case.''',
 'pycistopic': '''Package pinned pycisTopic2.0a's native collapsed-Gibbs LDA on the supplied complete scATAC binary region-presence matrix. Use CistopicObject binary_matrix as regions×cells sparse CSR and fragment_matrix=None; never relabel binary values as measured fragments. Use run_cgs_models, requested K topics and seed, native150 iterations, alpha50 with alpha_by_topic TRUE, eta0.1 with eta_by_topic FALSE, n_cpu1 for the model; do not replace with MALLET, sklearn or different LDA. Ray temporary sockets must live on Linux /tmp/ray, not the Windows-mounted work filesystem. Keep the default Ray memory guard. Output native cell_topic transposed into cells×topics in requested order, probability rows sum to1; no new subsampling/filtering. The original package resides in /opt/reference-env/bin/python, separate from the protocol bridge; its measured inventory is supplied equally to all arms. Other workflows are outside this case.''',
 'macs3': '''Package MACS3 3.0.3 native callpeak BAMPE, no control, requested qvalue and effective_genome_size, keep-dup all because input was producer-deduplicated. Use measured fragment spans; no Tn5 shift, single-end extension or added filtering. Input contains all retained alignments on declared complete primary nuclear chromosomes. Core TSV has exact native peak coordinates sorted lexically by chromosome/start/end, unique peak_id, GRCh38, narrowPeak column7 as score and score_kind macs3_fold_enrichment; invert native -log10 p/q values to probabilities, with missing native values remaining null. Do not treat peak evidence as replicate-level condition significance. Other workflows are outside this case.'''
}
CONTRACTS=dict(scpred='cell_annotation/reference_transfer@2.0.0',
               limma_voom='differential_expression/bulk_design_counts@1.0.0',
               pycistopic='dimensionality_reduction/atac_binary_embedding@1.0.0',
               macs3='peak_calling/bulk_paired_alignment@2.0.0')


def prepare(attempt=1, final=False):
    out=STUDY/f'heldout-preparation-{attempt:02d}';out.mkdir(exist_ok=False)
    inventory=read_json(STUDY/'heldout-environment-inventory-01/report.json')
    require(inventory['status']=='passed','E_INVENTORY','All shared base environments must be measured')
    calibration=read_json(STUDY/'experiment-calibration-selection-04/manifest.json')
    manifest={k:copy.deepcopy(calibration[k]) for k in ['arms','budgets','model','sif_builder_image','singularity_helper']}
    scratch_path=STUDY/'native-scratch-environments-01/report.json'
    scratch=read_json(scratch_path)
    bounded_path=STUDY/'bounded-sif-calibration-01/report.json'
    bounded=read_json(bounded_path)
    require(bounded['status']=='passed','E_RUNTIME','Bounded SIF conversion and native scratch probe must pass before freeze')
    require(len(scratch['runs'])==4 and all(r['status']=='passed' for r in scratch['runs']),'E_RUNTIME','All four native Docker scratch environments required')
    manifest['sif_builder_image']=bounded['builder_image_id']
    environment_files={str(scratch_path):sha256(scratch_path),str(bounded_path):sha256(bounded_path),
                       str(STUDY/'heldout-environment-inventory-01/report.json'):sha256(STUDY/'heldout-environment-inventory-01/report.json')}
    for inv in inventory['runs']:
        for asset in inv['inventories'].values():
            require(sha256(asset['path'])==asset['sha256'],'E_CHECKSUM','Measured environment inventory changed')
            environment_files[asset['path']]=asset['sha256']
    # Prospective full-input wall budget: four runtime fits (up to1h each),
    # finite model/build/repair budget. No change to any per-request timeout.
    manifest['budgets']['max_wall_seconds']=21600
    manifest.update(stage='prospective_heldout_warm_environment_comparison',cases=[],
        source_selection='Four predeclared families; native feasibility failures retained. No generated project adapter existed at selection.',
        independence='No project adapter/template for these four families. Does not claim the pretrained LLM has never seen source code.',
        environment_policy='Same measured native environment per family in all arms; source/environment preparation cost is separate. Not a cold-build superiority experiment.',
        independent_curator_status='pending_real_reviewer',human_reference_status='not_run_waiting_user_operators',
        hidden_reference_files_not_to_expose_to_model=True,manual_reference_preparation='Developer direct-original scripts, not human expert baseline time',
        development_calibration=str(STUDY/'experiment-calibration-04'),
        prospective_budget_reason='Native full-BAM feasibility reached1h and complete CPU LDA can require1h per input. Set6h whole-attempt budget equally before any heldout generation; token/call/build/repair limits unchanged.',
        runtime_scope='Docker29.1.3 on dedicated WSL; native SingularityCE4.6 in non-root offline Linux helper, direct HPC not_run')
    manifest['storage_policy']='All arms release only verified per-run input copies after container exit. Original inputs, requests, logs, failed work/cache, generated code and results retained; hash receipts record releases. No scientific request change.'
    readiness=[]
    recovery=ROOT/'artifacts/formal-recovery-20261126'
    reference_folders=dict(scpred=STUDY/'scpred-original-references-02',limma_voom=STUDY/'limmavoom-original-references-01',
                           pycistopic=recovery/'pycistopic-original-references-06',macs3=recovery/'macs3-heldout-original-references-03')
    for family in FAMILIES:
        inv=next(r for r in inventory['runs'] if r['family']==family)
        scratch_env=next(r for r in scratch['runs'] if r['family']==family)
        require(scratch_env['parent_image_id']==inv['image_id'],'E_IMAGE','Scratch base differs from measured native environment')
        public_inventory={key:Path(value['path']).read_text(encoding='utf8') for key,value in inv['inventories'].items()}
        case=dict(id=family,family=family,contract_id=CONTRACTS[family],base_image_id=scratch_env['image_id'],
                  native_parent_image_id=inv['image_id'],temporary_storage='Per-container Linux /tmp volume; independent /work. Exact same base per family in all arms.',
                  base_inventory=public_inventory,target=dict(os='linux',architecture='amd64',device='cpu',offline=True,python_environment='inherited'))
        case['goal']=GOALS[family]+'\nUse this exact public interface: '+CONTRACTS[family]+'. These scientific settings and environment inventory are identical in all arms; hidden reference code/results are not supplied. The base declares a writable Linux /tmp volume, suitable for Unix sockets; the dispatcher provides a separate writable /work. Ray can use object_store_memory=1073741824 and _temp_dir="/tmp/ray" without disabling its default memory guard.\nMeasured reusable base environment (metadata, not additional user inputs):\n'+json.dumps(public_inventory)
        source_name='limma' if family=='limma_voom' else family
        case['source_report']=str(STUDY/('heldout-source-review-02/resolved/sources.json' if family=='macs3' else f'source-build-refresh-03/{source_name}/resolved/sources.json'))
        refs=reference_folders[family];rp=refs/'report.json'
        state=read_json(rp) if rp.exists() else {'status':'not_run','runs':[]}
        readiness.append(dict(family=family,native_reference_report=str(rp),status=state['status']))
        if state['status']!='passed':continue
        require(len(state['runs'])==2 and all(r['status']=='passed' for r in state['runs']),'E_REFERENCE','Exactly two passing original inputs required')
        case['requests']=[];case['references']=[]
        for row in state['runs']:
            dest=Path(row['output'])
            if family=='scpred':request=STUDY/'annotation-data-02/method-inputs'/row['dataset']/'request.json'
            elif family=='limma_voom':request=STUDY/'bulk-data-05'/row['dataset']/'request.json'
            elif family=='pycistopic':request=Path(row['request'])
            else:request=Path(row['request'])
            case['requests'].append(str(request))
            files={str(rp):sha256(rp),str(refs/'protocol.json'):sha256(refs/'protocol.json')}
            files.update(environment_files)
            name='native_peaks.narrowPeak' if family=='macs3' else 'reference.tsv';files[str(dest/name)]=sha256(dest/name)
            for p in (refs/'code').iterdir():
                if p.is_file():files[str(p)]=sha256(p)
            case['references'].append(dict(path=str(dest),files=files))
        if family=='limma_voom':
            case['comparator']=dict(kind='native_bulk',columns=dict(effect='logFC',statistic='t',pvalue='P.Value',padj='adj.P.Val'),files=[])
        else:
            module={'scpred':'scpred_compare','pycistopic':'pycistopic_compare','macs3':'macs3_compare'}[family]
            case['comparator']=dict(kind='module',entrypoint=module+':compare',files=[str(ROOT/'evaluation'/(module+'.py'))])
        if family in ('scpred','limma_voom'):
            pkg,version=('scPred','1.9.2') if family=='scpred' else ('limma','3.62.2')
            case['version_checks']=[dict(argv=['Rscript','--vanilla','-e',f"cat(as.character(packageVersion('{pkg}')))"],expected=version)]
        elif family=='pycistopic':case['version_checks']=[dict(argv=['/opt/reference-env/bin/python','-I','-c',"import importlib.metadata as m;print(m.version('pycisTopic'))"],expected='2.0a0')]
        else:case['version_checks']=[dict(argv=['macs3','--version'],expected='macs3 3.0.3')]
        manifest['cases'].append(case)
    write_json(out/'readiness.json',dict(status='ready' if len(manifest['cases'])==4 else 'waiting_for_native_references',
        cases=readiness,heldout_generation_started=False,driver_sha256=sha256(__file__),human_baseline='not_run'))
    write_json(out/'manifest.candidate.json',manifest)
    if not final:
        print(dict(status='prepared_not_frozen',ready_families=len(manifest['cases']),planned=4),flush=True);return
    require(len(manifest['cases'])==4,'E_REFERENCE','No candidate removed to hide a feasibility failure; complete native references or prospectively document changed eligibility')
    selection=STUDY/'heldout-selection-01';selection.mkdir(exist_ok=False)
    order=[dict(case=family,arm=arm) for family in FAMILIES for arm in ARMS]
    random.Random(20261126).shuffle(order);manifest['execution_order']=order;manifest['order_seed']=20261126
    manifest['environment_inventory_files']={str(STUDY/'heldout-environment-inventory-01/report.json'):sha256(STUDY/'heldout-environment-inventory-01/report.json')}
    write_json(selection/'manifest.json',manifest)
    print(freeze(selection/'manifest.json',selection/'lock.json'),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--attempt',type=int,default=1);p.add_argument('--freeze',action='store_true');a=p.parse_args();prepare(a.attempt,a.freeze)
