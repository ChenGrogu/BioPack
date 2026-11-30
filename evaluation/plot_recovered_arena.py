"""Evidence-origin matrix from accepted records; no scientific fitting or ranking."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require
from evaluation.recovered_arena_baseline_fidelity import path_independent_request


def main(output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle,Patch
    base=ROOT/'artifacts/training-recovery-20261127'
    evidence=base/'recovered-arena-summary-01/acceptance.json'
    lock_path=base/'recovered-arena-selection-01/lock.json'
    sources=Path('D:/BioPack/formal-study-20261125/heldout-preparation-04/manifest.candidate.json')
    result,lock,manifest=map(read_json,(evidence,lock_path,sources))
    require(result['all_cells_passed_independent_fidelity'] and len(result['rows'])==36,'E_EVIDENCE','Figure requires accepted complete evidence')
    dest=Path(output).resolve();dest.mkdir(parents=True,exist_ok=False)
    panels=[('scpred','A  scRNA reference annotation',['scmap-reference','singler-reference','scpred_reference_transfer'],
             ['scmap','SingleR','scPred'],['Muraro\nall query donors','Segerstolpe\nall query donors','Baron\nquery donor 4']),
            ('limma_voom','B  Bulk RNA differential expression',['pydeseq2-rna-design','edger-rna-design','limma_voom_bulk_design'],
             ['PyDESeq2','edgeR','limma-voom'],['Bottomly\n21 mice','Mammary luminal\n6 samples','Mammary basal\n6 samples'])]
    bindings=[]
    for family,*_ in panels:
        selected=next(f for f in lock['families'] if f['id']==family)
        case=next(c for c in manifest['cases'] if c['id']==family)
        for old,new in zip(case['requests'],selected['requests'][:2]):
            require(path_independent_request(read_json(old))==path_independent_request(read_json(new['path'])),
                    'E_LABEL','Source request cannot label a different public input')
            bindings.append(dict(original_request=old,original_sha256=sha256(old),public_request=new))
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8,'pdf.fonttype':42,'svg.fonttype':'none'})
    fig,axes=plt.subplots(2,1,figsize=(7.1,6.3))
    fig.subplots_adjust(left=.18,right=.98,top=.74,bottom=.18,hspace=1.05)
    colors={True:'#356998',False:'#E4E9EE'}
    for ax,(family,title,methods,labels,datasets) in zip(axes,panels):
        selected=next(f for f in lock['families'] if f['id']==family)
        lookup={(r['method'],r['request_sha256'],r['runtime']):r for r in result['rows'] if r['family']==family}
        for y,method in enumerate(methods):
            for i,request in enumerate(selected['requests']):
                for k,runtime in enumerate(('docker','singularity')):
                    x=i*2+k;row=lookup[(method,request['sha256'],runtime)];new=row['new_execution']
                    ax.add_patch(Rectangle((x+.04,y+.04),.92,.92,facecolor=colors[new],edgecolor='white',linewidth=.5))
                    ax.text(x+.5,y+.5,'N' if new else 'R',ha='center',va='center',color='white' if new else '#273746',fontsize=10,fontweight='bold')
        ax.set_xlim(0,6);ax.set_ylim(3,0);ax.set_yticks([.5,1.5,2.5],labels)
        ax.set_xticks([i+.5 for i in range(6)],['Docker','SIF']*3)
        ax.tick_params(length=0,pad=6);ax.set_title(title,loc='left',fontsize=10,fontweight='bold',pad=36)
        for i,label in enumerate(datasets):ax.text(i*2+1,-.20,label,ha='center',va='bottom',fontsize=8)
        for x in (2,4):ax.axvline(x,color='#ADB8C1',linewidth=.6)
        for spine in ax.spines.values():spine.set_visible(False)
    fig.text(.035,.974,'Two recovered methods extend existing arenas',fontsize=12,fontweight='bold',va='top')
    fig.text(.035,.936,'All 36 cells passed interface and original-method checks',fontsize=9,color='#384859',va='top')
    fig.legend(handles=[Patch(facecolor=colors[True],label='N  New execution (20)'),Patch(facecolor=colors[False],label='R  Reused result (16)')],
               loc='upper left',bbox_to_anchor=(.025,.905),frameon=False,ncol=2,fontsize=8)
    fig.text(.035,.10,'18 method-input pairs; 18 independent references (2 new, 16 reused).',fontsize=8)
    fig.text(.035,.066,'SIF: SingularityCE in a non-root Linux helper; direct HPC testing remains pending.',fontsize=7.5)
    fig.text(.035,.033,'Development replay. Runtime cells are technical executions, not independent studies.',fontsize=7.5,color='#485767')
    for ext in ('png','pdf','svg'):fig.savefig(dest/('arena-evidence.'+ext),dpi=300,facecolor='white')
    plt.close(fig)
    caption=('Evidence matrix for two development arenas. Each task contains three methods and three full public input instances, executed with Docker and native SIF under SingularityCE in a non-root Linux helper. '
             'N denotes a newly executed analysis and R an explicitly reused accepted result. All 36 cells passed the applicable output and independent original-method checks. '
             'The 18 unique method/input pairs use 18 independent original-method fits, of which two were newly completed in this increment. '
             'Input content, parameters, shared readers and frozen comparators were unchanged within each replacement group. Mammary luminal/basal inputs and Baron donors do not represent additional independent studies. '
             'This is an exposed-method development replay, not a new heldout success rate or biological algorithm ranking. The original 12-condition comparison and its failures remain unchanged.\n')
    (dest/'caption.md').write_text(caption,encoding='utf8')
    import shutil
    shutil.copyfile(__file__,dest/'plot_source.py')
    write_json(dest/'provenance.json',dict(status='generated_from_recorded_evidence',new_fits=0,matplotlib_version=matplotlib.__version__,
        sources={str(p):sha256(p) for p in (evidence,lock_path,sources,Path(__file__))},dataset_bindings=bindings,
        outputs={p.name:sha256(p) for p in dest.iterdir() if p.is_file()}))
    print(dest)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);main(p.parse_args().output)
