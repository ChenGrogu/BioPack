"""Descriptive plot of actual seed outputs; never fits or pools seed replicates."""
import argparse
from pathlib import Path
import shutil
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json, write_json, require, sha256
from biopack.study import verify_files


def main(summary, output):
    import numpy as np
    import pandas as pd
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    source=Path(summary).resolve(); report=read_json(source/'report.json')
    require(report['status']=='completed_descriptive_seed_summary','E_UPSTREAM','Terminal seed summary required')
    verify_files(report['source_files'])
    for relative,expected in report['outputs'].items():
        require(sha256(source/relative)==expected,'E_CHECKSUM','Seed table changed')
    table=pd.read_csv(source/'seed-metrics.tsv',sep='\t')
    require(len(table)==9 and not table.duplicated(['dataset','seed']).any(),'E_SELECTION','Expected nine unique fixed-input seed rows')
    datasets=report['datasets']; require(len(datasets)==3,'E_SELECTION','Three complete query inputs required')
    keys=['accuracy_all_labeled','macro_f1','assignment_coverage']
    require(np.isfinite(table[keys].to_numpy()).all() and table[keys].ge(0).all().all() and table[keys].le(1).all().all(),
            'E_METRIC','Expected finite fractions in [0,1]')
    out=Path(output).resolve();out.mkdir(parents=True,exist_ok=False)
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8,'pdf.fonttype':42,'svg.fonttype':'none'})
    fig,axes=plt.subplots(1,3,figsize=(7.2,4.1),sharey=True)
    fig.subplots_adjust(left=.08,right=.98,bottom=.38,top=.78,wspace=.23)
    labels={'muraro_all_donors':'Muraro','segerstolpe_all_donors':'Segerstolpe','baron_added_donor_4':'Baron donor 4'}
    colors=['#2F6B91','#C07735','#397F63'];markers=['o','s','^']; handles=[]; legends=[]
    for dataset,color,marker in zip(datasets,colors,markers):
        rows=table[table.dataset==dataset].set_index('seed')
        require(set(rows.index)=={17,29,43},'E_SELECTION','Selected seeds changed')
        require(rows.query_count.nunique()==rows.labeled_query_count.nunique()==1,'E_ID','Query denominator differs across seeds')
        for ax,key in zip(axes,keys):
            line,=ax.plot(range(3),rows.loc[[17,29,43],key],color=color,marker=marker,markersize=4,linewidth=1.1)
        handles.append(line)
        legends.append(f"{labels[dataset]}: {int(rows.query_count.iloc[0]):,} queries; {int(rows.labeled_query_count.iloc[0]):,} labeled")
    for ax,title in zip(axes,['A  Annotation agreement','B  Macro F1','C  Assignment coverage']):
        ax.set_title(title,loc='left',fontsize=8.5,fontweight='bold')
        ax.set(xticks=range(3),xticklabels=['17','29','43'],xlabel='Random seed',ylim=(0,1.02),xlim=(-.25,2.25))
        ax.grid(axis='y',color='#E4E9EC',linewidth=.6);ax.set_axisbelow(True)
        ax.spines[['top','right']].set_visible(False)
    axes[0].set_ylabel('Fraction')
    fig.text(.08,.94,'scPred | fixed-input seed observations',fontsize=12,fontweight='bold')
    fig.text(.08,.885,'Three complete query inputs; seeds are technical repeats, not independent cohorts.',fontsize=8,color='#48545B')
    fig.legend(handles,legends,loc='lower left',bbox_to_anchor=(.07,.12),frameon=False,fontsize=8,ncol=1)
    fig.text(.08,.065,'Seed 17 reused; six new seed/input pairs. Accuracy and F1 use labeled queries; coverage uses all queries.',fontsize=7)
    fig.text(.08,.025,'Agreement with published annotations, not biological ground truth. No significance test or method ranking.',fontsize=7,color='#48545B')
    for suffix in ('pdf','svg','png'):fig.savefig(out/f'scpred-seeds.{suffix}',dpi=300,facecolor='white')
    plt.close(fig)
    shutil.copyfile(source/'seed-metrics.tsv',out/'seed-metrics.tsv')
    shutil.copyfile(Path(__file__),out/'plot_source.py')
    (out/'caption.md').write_text('Fixed-input scPred seed observations. Each line connects three technical seeds for one complete query input. '
        'The reference dataset, source version, preprocessing, classification settings and probability threshold remain fixed. '
        'Seed 17 results are reused from the accepted arena; seeds 29 and 43 have independent original-method comparisons. '
        'Accuracy and macro F1 compare predictions with available published labels and retain abstentions as incorrect. '
        'Coverage uses all query objects. Seeds are not independent cohorts, and this plot adds no fit, hypothesis test, '
        'biological superiority claim or primary automatic-onboarding success. A failed container launch and explicit SSD recovery '
        'remain in the execution evidence. Exact values are provided in seed-metrics.tsv.\n',encoding='utf8')
    write_json(out/'provenance.json',dict(status='generated_from_verified_terminal_results',new_fits=0,
        source_files={str(source/'report.json'):sha256(source/'report.json'),str(source/'seed-metrics.tsv'):sha256(source/'seed-metrics.tsv'),str(Path(__file__)):sha256(__file__)},
        outputs={p.name:sha256(p) for p in out.iterdir() if p.is_file()},posthoc=True,
        limits='Descriptive technical repeats; no primary acceptance change or biological superiority inference.'))
    print(out,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--summary',required=True);parser.add_argument('--output',required=True)
    args=parser.parse_args();main(args.summary,args.output)
