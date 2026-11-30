"""Immutable figure/table inputs from actual reports; no predicted outcomes.

Snapshots do not turn a runtime exit into scientific acceptance. Formal rows,
development runs, semantic diagnostics and real-operator controls remain apart.
"""
import argparse
import csv
from datetime import datetime,timezone
from pathlib import Path
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require
from evaluation.formal_checkpoint import REPORTS

STUDY=Path('D:/BioPack/formal-study-20261125')
SSD=ROOT/'artifacts/formal-recovery-20261126'
ARMS=['full','generic_agent','no_internal_semantic_checks']
FAMILIES=['scpred','limma_voom','pycistopic','macs3']


def table(path,rows,fields):
    with path.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,delimiter='\t',extrasaction='ignore');w.writeheader();w.writerows(rows)


def collect(output):
    output.mkdir(parents=True,exist_ok=False);snap=output/'reports';snap.mkdir();sources=[];docs={}
    paths={str(STUDY/p) for p in REPORTS.values()}
    # Inventory every recorded recovery report, including failed development
    # and host attempts. No successes-only discovery filter.
    paths.update(str(p) for p in SSD.glob('*/report.json'))
    paths.update(str(p) for p in SSD.glob('*/analysis/report.json'))
    paths.update(str(p) for p in SSD.glob('*/batch.json'))
    paths.update(str(p) for p in (STUDY/'heldout-comparison-01').glob('*.external-judge.json'))
    paths.update(str(p) for p in (STUDY/'heldout-comparison-02').glob('*.external-judge.json'))
    paths.update(str(p) for p in (SSD/'posthoc-prompt-parity-comparison-02').glob('*.external-judge.json'))
    for i,path in enumerate(sorted(paths)):
        source=Path(path)
        if not source.is_file():sources.append(dict(source=path,status='not_run',snapshot=None));continue
        # Parse the exact captured bytes, even when a queue advances mid-read.
        content=source.read_bytes();dest=snap/f'{i:03d}.json';dest.write_bytes(content)
        doc=read_json(dest);docs[path]=doc
        sources.append(dict(source=path,status=doc.get('status','not_recorded'),snapshot=dest.relative_to(output).as_posix(),sha256=sha256(dest)))
    rows=[]
    for path,doc in docs.items():
        for i,row in enumerate(doc.get('runs',doc.get('attempts',[]))):
            if not isinstance(row,dict):continue
            rows.append(dict(source_report=path,row_index=i,stage=row.get('stage'),dataset=row.get('dataset',row.get('file_id',row.get('case'))),
                             method=row.get('method',row.get('family')),runtime=row.get('runtime'),arm=row.get('arm'),status=row.get('status'),
                             observed=row.get('observed'),error_code=row.get('code'),elapsed_seconds=row.get('elapsed_seconds'),
                             output=row.get('output'),request_sha256=row.get('request_sha256')))
    table(output/'all_recorded_rows.tsv',rows,['source_report','row_index','stage','dataset','method','runtime','arm','status','observed','error_code','elapsed_seconds','output','request_sha256'])
    batch=docs.get(str(SSD/'heldout-batch-plan-04/batch.json'),{})
    attempt={(r['case'],r['arm']):r for r in batch.get('attempts',[])}
    formal=[dict(case=f,arm=a,status=attempt.get((f,a),{}).get('status','not_run'),
                 external_judge=attempt.get((f,a),{}).get('external_judge'),
                 elapsed_seconds=attempt.get((f,a),{}).get('elapsed_seconds_including_external_judging')) for f in FAMILIES for a in ARMS]
    table(output/'formal_all_12_planned.tsv',formal,['case','arm','status','external_judge','elapsed_seconds'])
    annotation=[]
    for name in ('annotation-analysis-02','arena-added-analysis-01'):
        doc=docs.get(str(STUDY/name/'report.json'),{})
        for row in doc.get('runs',[]):
            if row.get('runtime')!='docker' or row.get('status')!='passed':continue
            metrics=row.get('metrics') or {}
            if metrics.get('semantic_type')!='agreement_with_published_annotation':continue
            annotation.append(dict(dataset=row['dataset'],method=row['method'],source_report=str(STUDY/name/'report.json'),
                                   **{k:metrics.get(k) for k in ('query_count','labeled_query_count','unlabeled_query_count','macro_f1','balanced_accuracy','assignment_coverage')}))
    table(output/'annotation_author_label_agreement.tsv',annotation,['dataset','method','query_count','labeled_query_count','unlabeled_query_count','macro_f1','balanced_accuracy','assignment_coverage','source_report'])
    semantic=docs.get(str(STUDY/'semantic-analysis-01/report.json'),{}).get('runs',[])
    diagnostic=[]
    for arm in ('json_schema_and_file_semantics','json_schema_only'):
        for validity in ('valid','invalid'):
            subset=[r for r in semantic if r['arm']==arm and r['validity']==validity]
            diagnostic.append(dict(arm=arm,validity=validity,total=len(subset),accepted=sum(r['observed']=='accepted' for r in subset),rejected=sum(r['observed']=='rejected' for r in subset)))
    table(output/'semantic_diagnostics.tsv',diagnostic,['arm','validity','total','accepted','rejected'])
    stability=[];seed=SSD/'atac-seed-sensitivity-01/stability.json'
    if seed.is_file():
        dest=snap/'seed-stability.json';dest.write_bytes(seed.read_bytes());doc=read_json(dest)
        sources.append(dict(source=str(seed),status=doc['status'],snapshot=dest.relative_to(output).as_posix(),sha256=sha256(dest)))
        for r in doc['runs']:
            for item in r.get('comparisons',[]):stability.append(dict(dataset=r['dataset'],method=r['method'],**item))
    table(output/'atac_seed_descriptive.tsv',stability,['dataset','method','seed_a','seed_b','cells','normalized_gram_distance','interpretation'])
    record=dict(status='evidence_snapshot_not_final_acceptance',captured_utc=datetime.now(timezone.utc).isoformat(),
                driver_sha256=sha256(__file__),sources=sources,formal_rows=formal,annotation=annotation,semantic=diagnostic,seed_stability=stability,
                formal_candidate_families=4,formal_planned_rows=12,actual_generation_attempts=batch.get('actual_generation_attempts',0),
                human_control='not_run_waiting_real_operators',independent_classification_review='pending_real_reviewer',
                monetary_cost=None,raw_rows_are_not_independent_experiments=True,
                catalog_validated_profiles=0,runtime_scope='Docker WSL and native SIF in nonroot offline Linux helpers; direct HPC not_run',
                publication_complete=False)
    write_json(output/'evidence.json',record)
    return record


def plot(output,record):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.patches as patches
    import numpy as np
    plt.rcParams.update({'font.family':'sans-serif','font.sans-serif':['Arial','DejaVu Sans'],'font.size':8,
                         'axes.titlesize':9,'axes.labelsize':8,'xtick.labelsize':7,'ytick.labelsize':7,
                         'pdf.fonttype':42,'ps.fonttype':42,'svg.fonttype':'none','axes.spines.top':False,'axes.spines.right':False})
    fig,axes=plt.subplots(2,2,figsize=(7.2,6.4),layout='constrained')
    ax=axes[0,0];colors={'passed':'#009E73','failed':'#D55E00','blocked_prerequisite':'#E69F00','running':'#56B4E9','not_run':'#EEEEEE'}
    symbols={'passed':'P','failed':'F','blocked_prerequisite':'B','running':'R','not_run':'—'}
    for r in record['formal_rows']:
        x=ARMS.index(r['arm']);y=FAMILIES.index(r['case']);s=r['status']
        ax.add_patch(patches.Rectangle((x-.46,y-.43),.92,.86,facecolor=colors.get(s,'#EEEEEE'),edgecolor='white'))
        ax.text(x,y,symbols.get(s,'?'),ha='center',va='center')
    ax.set(xlim=(-.5,2.5),ylim=(3.5,-.5),xticks=range(3),xticklabels=['Full','Generic','No shared\ncontent checks'],
           yticks=range(4),yticklabels=['scPred','limma–voom','pycisTopic','MACS3'],title='Automatic packaging: 12 planned cases')
    ax.spines[['left','bottom']].set_visible(False);ax.tick_params(length=0)
    ax.text(0,-.21,'P passed · F failed · B prerequisite blocked\nR running · — not run; human controls pending',transform=ax.transAxes,fontsize=6.8)
    ax=axes[0,1];validities=['valid','invalid'];width=.34
    for i,(arm,label,color) in enumerate([('json_schema_and_file_semantics','Schema + content','#0072B2'),('json_schema_only','Schema only','#E69F00')]):
        rows=[next(r for r in record['semantic'] if r['arm']==arm and r['validity']==v) for v in validities]
        values=[r['accepted'] for r in rows];bars=ax.bar(np.arange(2)+(i-.5)*width,values,width,label=label,color=color,hatch='' if i==0 else '//')
        for bar,row in zip(bars,rows):ax.text(bar.get_x()+bar.get_width()/2,bar.get_height()+.45,f"{row['accepted']}/{row['total']}",ha='center',fontsize=7)
    ax.set(xticks=[0,1],xticklabels=['Valid inputs','Invalid inputs'],ylim=(0,23),ylabel='Accepted requests',title='File-content diagnostic checks')
    ax.legend(frameon=False,fontsize=7,loc='upper center',bbox_to_anchor=(.5,-.12),ncol=1)
    ax=axes[1,0];datasets=['muraro_all_donors','segerstolpe_all_donors','baron_added_donor_4']
    for method,label,color,marker in [('scmap-reference','scmap','#0072B2','o'),('singler-reference','SingleR','#D55E00','s')]:
        for i,ds in enumerate(datasets):
            rs=[r for r in record['annotation'] if r['dataset']==ds and r['method']==method]
            if rs:ax.scatter(i+(-.06 if marker=='o' else .06),rs[0]['macro_f1'],s=27,color=color,marker=marker,label=label if i==0 else None)
    ax.set(xticks=range(3),xticklabels=['Muraro','Segerstolpe','Baron donor 4'],ylim=(0,1.05),ylabel='Macro-F1 (published labels)',title='Complete-query annotation agreement')
    ax.legend(frameon=False,fontsize=7,loc='lower left');ax.text(0,-.18,'Each point is one method/query dataset; no cell-level CI.',transform=ax.transAxes,fontsize=6.8)
    ax=axes[1,1];rows=record['seed_stability']
    if not rows:
        ax.text(.5,.5,'Full-capture seed runs pending\nNo values imputed',ha='center',va='center',transform=ax.transAxes,color='#666666')
        ax.set(xticks=[],yticks=[],title='ATAC within-method seed sensitivity')
    else:
        capture_labels={'10k_PBMC_Multiome_nextgem_Chromium_X':'X',
                        'pbmc_granulocyte_sorted_10k':'G','atac_pbmc_10246':'N'}
        groups=[(ds,m) for ds in capture_labels for m in ('signac-lsi-binary','snapatac2-spectral-binary')
                if any(r['dataset']==ds and r['method']==m for r in rows)]
        for i,key in enumerate(groups):
            values=[r['normalized_gram_distance'] for r in rows if (r['dataset'],r['method'])==key]
            ax.scatter(np.linspace(i-.12,i+.12,len(values)),values,s=16,color='#0072B2' if 'signac' in key[1] else '#D55E00')
        ax.set(xticks=range(len(groups)),xticklabels=[capture_labels[ds]+'\n'+('LSI' if 'signac' in m else 'Spectral') for ds,m in groups],
               ylim=(-.035,1.45),yticks=[0,.5,1,2**.5],yticklabels=['0','0.5','1.0','sqrt(2)'],
               ylabel='Normalized Gram distance',title='ATAC within-method seed sensitivity')
        maximum=max(r['normalized_gram_distance'] for r in rows)
        ax.text(.04,.80,f'All {len(rows)} distances ≤ {maximum:.2e}\nNear the trace-subtraction precision floor\nNo resolved method ranking',
                transform=ax.transAxes,fontsize=7,va='top')
        ax.text(0,-.28,'X Chromium X · G granulocyte-sorted · N 10k nuclei\nThree seed pairs each; descriptive, not biological accuracy.',transform=ax.transAxes,fontsize=6.5)
    for letter,ax in zip('ABCD',axes.flat):ax.text(-.16,1.09,letter,transform=ax.transAxes,fontweight='bold',fontsize=11)
    fig.savefig(output/'figure2-evidence.pdf',bbox_inches='tight')
    fig.savefig(output/'figure2-evidence.svg',bbox_inches='tight')
    fig.savefig(output/'figure2-evidence.eps',bbox_inches='tight')
    fig.savefig(output/'figure2-evidence.png',dpi=600,bbox_inches='tight')
    fig.savefig(output/'figure2-evidence.tiff',dpi=600,bbox_inches='tight',pil_kwargs={'compression':'tiff_lzw'})
    plt.close(fig)
    (output/'figure2-caption.md').write_text('''Figure 2. Actual packaging and analysis evidence at the stated snapshot. A, all four selected families and all three automatic conditions remain visible; a blocked prerequisite is not an attempted generation or a passed delivery. The third condition removes shared content checks; generated adapters may still contain their own checks. Separately generated attempts are not a paired causal ablation. Human controls remain unmeasured. B, 18 valid/invalid pairs under two predeclared checking policies; these are software/data diagnostics, not biological fits or a claim that all general agents accept invalid inputs. C, agreement with published cell annotations on complete eligible queries. Unassigned labeled cells remain in the score denominator; unlabeled queries are counted in the source table, not given invented truth labels. D, pairwise within-method sensitivity across seeds 17/29/43 on three complete ATAC captures, when available. Distances are descriptive and are not biological accuracy. No confidence intervals or significance tests are attached to this small, nested set. Earlier failures and recoveries remain in all_recorded_rows.tsv; repeated runtimes and retries are not independent samples. Primary outcomes remain separate from post-hoc clarification and development recovery. Human controls and independent review must be reported at their actual status; the figure is not a declaration of publication completion.\n''',encoding='utf8')
    write_json(output/'figure-index.json',dict(evidence_sha256=sha256(output/'evidence.json'),files={p.name:sha256(p) for p in output.glob('figure2-*')}))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--label',required=True);args=parser.parse_args()
    require(re.fullmatch('[a-zA-Z0-9_-]{1,60}',args.label),'E_PATH','Safe unique snapshot label required')
    dest=SSD/('publication-evidence-'+args.label);record=collect(dest);plot(dest,record);print(dest)
