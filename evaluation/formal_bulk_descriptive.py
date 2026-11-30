"""Exploratory agreement of existing full-data differential outputs.

No new fits, biological truth, FDR estimates or hypothesis tests. Common tested
features and all input denominators are explicit; missing values stay missing.
"""
import argparse
import csv
from datetime import datetime,timezone
from itertools import combinations
from pathlib import Path
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd
from biopack.common import ROOT,read_json,write_json,sha256,require

STUDY=Path('D:/BioPack/formal-study-20261125');SSD=ROOT/'artifacts/formal-recovery-20261126'


def describe(a,b,alpha):
    require(a.feature_id.is_unique and b.feature_id.is_unique,'E_ID','Feature identities must be unique')
    require(a.feature_id.tolist()==b.feature_id.tolist(),'E_ID','Different ordered feature universe')
    require(set(a.effect_kind)==set(b.effect_kind)=={'log2_fold_change'},'E_SEMANTICS','Effect meanings differ')
    tested_a=a.test_status.eq('tested') & np.isfinite(a.padj) & np.isfinite(a.pvalue) & np.isfinite(a.effect)
    tested_b=b.test_status.eq('tested') & np.isfinite(b.padj) & np.isfinite(b.pvalue) & np.isfinite(b.effect)
    common=tested_a & tested_b
    x,y=a.loc[common,'effect'],b.loc[common,'effect']
    p,q=a.loc[common,'pvalue'],b.loc[common,'pvalue']
    selected_a=a.loc[common,'padj']<alpha;selected_b=b.loc[common,'padj']<alpha
    union=int((selected_a|selected_b).sum());intersection=int((selected_a&selected_b).sum())
    def rho(left,right):
        if len(left)<2 or left.nunique()<2 or right.nunique()<2:return None
        value=left.rank(method='average').corr(right.rank(method='average'))
        return float(value) if np.isfinite(value) else None
    record=dict(input_features=len(a),tested_method_a=int(tested_a.sum()),tested_method_b=int(tested_b.sum()),
        jointly_tested=int(common.sum()),excluded_from_pair=int((~common).sum()),alpha=alpha,
        effect_spearman=rho(x,y),pvalue_rank_spearman=rho(p,q),
        sign_agreement=float((np.sign(x)==np.sign(y)).mean()) if len(x) else None,
        significant_a_on_common=int(selected_a.sum()),significant_b_on_common=int(selected_b.sum()),
        significant_intersection=intersection,significant_union=union,
        significant_jaccard=intersection/union if union else None,
        empirical_fdr=None,biological_accuracy=None,
        interpretation='Exploratory agreement, not accuracy; no independent truth or significance test')
    return record,common


def main(label):
    out=SSD/('bulk-descriptive-'+label);out.mkdir(exist_ok=False);snap=out/'evidence';snap.mkdir()
    write_json(out/'protocol.json',dict(status='exploratory_summary_after_existing_fits',driver_sha256=sha256(__file__),
        targets=['signed log2 fold-change Spearman','raw p-value rank Spearman','sign agreement','BH-significant-set Jaccard'],
        universe='Same full ordered feature set; pair summaries use finite jointly tested genes and report excluded count',
        cutoff='Original request alpha, unchanged',zero_union='null, not invented perfect or zero agreement',
        filters_added=False,fits_added=0,hypothesis_tests=False,primary_system_endpoint=False))
    groups={};sources=[];rows=[]
    for name in ('bulk-analysis-01','arena-added-analysis-01'):
        base=STUDY/name;report=read_json(base/'report.json');lock=read_json(base/'lock.snapshot.json')
        for filename in ('report.json','lock.snapshot.json'):
            (snap/(name+'-'+filename)).write_bytes((base/filename).read_bytes())
        sources.append(dict(path=str(base/'report.json'),sha256=sha256(base/'report.json'),lock_sha256=sha256(base/'lock.snapshot.json')))
        for r in report['runs']:
            if r['runtime']!='docker' or r['status']!='passed':continue
            ds=next(d for d in lock['datasets'] if d['id']==r['dataset'])
            if ds['contract_id']!='differential_expression/bulk_design_counts@1.0.0':continue
            request=Path(ds['request']);require(sha256(request)==r['request_sha256']==ds['request_sha256'],'E_FROZEN','Original request changed')
            result_path=Path(r['output'])/'result.json';require(sha256(result_path)==r['result_sha256'],'E_CHECKSUM','Original result changed')
            result=read_json(result_path);p=(result_path.parent/result['outputs']['core']['path']).resolve()
            require(p.is_relative_to(result_path.parent.resolve()),'E_PATH','Core path escapes output')
            require(sha256(p)==result['outputs']['core']['sha256'],'E_CHECKSUM','Core table changed')
            group=groups.setdefault(ds['id'],[])
            group.append(dict(method=r['method'],request=read_json(request),request_sha256=sha256(request),
                table=pd.read_csv(p,sep='\t',dtype={'feature_id':str}),core_path=str(p),core_sha256=sha256(p),cohort=ds['cohort']))
    plot_rows=[]
    for dataset,methods in groups.items():
        for a,b in combinations(methods,2):
            require(a['request_sha256']==b['request_sha256'],'E_REQUEST','Methods used different request bytes')
            metrics,mask=describe(a['table'],b['table'],a['request']['parameters']['alpha'])
            row=dict(dataset=dataset,cohort=a['cohort'],method_a=a['method'],method_b=b['method'],
                request_sha256=a['request_sha256'],contrast=a['request']['parameters']['contrast'],
                sources=[dict(path=m['core_path'],sha256=m['core_sha256']) for m in (a,b)],**metrics)
            rows.append(row);plot_rows.append((row,a['table'].loc[mask,'effect'].to_numpy(),b['table'].loc[mask,'effect'].to_numpy()))
    require(len(rows)==3,'E_EVIDENCE','Expected three original full-data method comparisons')
    write_json(out/'report.json',dict(status='passed_exploratory_summary',sources=sources,runs=rows,
        protocol_sha256=sha256(out/'protocol.json'),captured_utc=datetime.now(timezone.utc).isoformat(),
        new_scientific_fits=0,independent_native_comparisons_added=0,biological_accuracy=None,
        limitation='Luminal and basal share a study; gene counts, runtimes and views are not independent study replicates'))
    fields=[k for k in rows[0] if k not in ('sources','contrast')]
    with (out/'pairwise-descriptive.tsv').open('w',encoding='utf8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields,delimiter='\t',extrasaction='ignore');writer.writeheader();writer.writerows(rows)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.family':'sans-serif','font.sans-serif':['Arial','DejaVu Sans'],'font.size':8,
        'axes.labelsize':8,'axes.titlesize':9,'xtick.labelsize':7,'ytick.labelsize':7,'pdf.fonttype':42,'svg.fonttype':'none',
        'axes.spines.top':False,'axes.spines.right':False})
    fig,axes=plt.subplots(1,3,figsize=(7.2,2.6),layout='constrained')
    names={'bottomly_21_mice':'Bottomly: 21 mice','mammary_luminal_6':'Mammary: 6 luminal samples','mammary_basal_6':'Mammary: 6 basal samples'}
    for letter,ax,(row,x,y) in zip('ABC',axes,plot_rows):
        ax.scatter(x,y,s=2,alpha=.3,color='#0072B2',rasterized=True,edgecolors='none')
        limit=float(max(np.max(np.abs(x)),np.max(np.abs(y))))*1.03
        ax.plot([-limit,limit],[-limit,limit],color='#777777',linewidth=.6,linestyle='--',zorder=0)
        ax.set(xlim=(-limit,limit),ylim=(-limit,limit),xlabel=r'PyDESeq2 $\log_2$ fold change',ylabel=r'edgeR $\log_2$ fold change',title=names[row['dataset']])
        ax.set_aspect('equal');ax.text(-.20,1.08,letter,transform=ax.transAxes,fontweight='bold',fontsize=11)
        ax.text(.03,.97,f"n = {row['jointly_tested']:,}\nSpearman ρ = {row['effect_spearman']:.5f}",transform=ax.transAxes,ha='left',va='top',fontsize=7)
    for ext in ('pdf','svg','png'):fig.savefig(out/('bulk-effect-agreement.'+ext),dpi=400,bbox_inches='tight')
    plt.close(fig)
    (out/'caption.md').write_text('Exploratory agreement of signed effect estimates from complete retained bulk RNA inputs. Every finite jointly tested gene is shown; no effect-size or significance threshold filters the scatter. Dashed lines indicate numerical equality, not a biological gold standard. The accompanying table reports the complete input, per-method tested and common-tested feature counts, signed effect and raw p-value rank correlations, sign agreement and overlap of BH-significant sets at the original alpha=0.05. Correlations are descriptive, without inferential P values or gene-level confidence intervals. Luminal and basal panels are compartments of the same study. No empirical FDR, true-positive rate or method-accuracy conclusion is supported by these data. No new model fits were performed.\n',encoding='utf8')
    write_json(out/'figure-index.json',dict(report_sha256=sha256(out/'report.json'),files={p.name:sha256(p) for p in out.glob('bulk-effect-*')}))
    print(out)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--label',required=True);a=p.parse_args()
    require(re.fullmatch('[A-Za-z0-9_-]{1,60}',a.label),'E_PATH','Safe new label required');main(a.label)
