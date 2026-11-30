"""Six direct original-method fits for the newly added complete datasets."""
from pathlib import Path
import os
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.study import verify_files
from singler_compare import compare as compare_singler
from scmap_compare import compare as compare_scmap
from atac_compare import compare as compare_atac
from experiment_judge import native_bulk


def main():
    study=Path('D:/BioPack/formal-study-20261125');select=study/'arena-added-selection-01'
    require(sha256(__file__)==read_json(select/'reference-driver.json')['sha256'], 'E_FROZEN', 'Original-reference driver changed')
    analysis=read_json(study/'arena-added-analysis-01/report.json')
    require(analysis['status']!='running','E_UPSTREAM','Wait for added-data analyses')
    lock=read_json(select/'lock.json');protocol=read_json(select/'protocol.json')
    verify_files(lock['files']);verify_files(protocol['reference_files'])
    out=study/'arena-added-references-01';out.mkdir(exist_ok=False)
    rows=[];comparisons=[]
    record=dict(status='running',planned_independent_fits=6,planned_comparisons=12,runs=rows,comparisons=comparisons,
        lock_sha256=sha256(select/'lock.json'),driver_sha256=sha256(__file__),
        source_reference_files=protocol['reference_files'],formal_heldout=False)
    write_json(out/'report.json',record)
    with process.runtime_session():
        for case in [r for r in analysis['runs'] if r['runtime']=='docker']:
            dest=out/case['dataset']/case['method'];dest.mkdir(parents=True);work=dest/'work';work.mkdir()
            row=dict(dataset=case['dataset'],method=case['method'],status='not_run',output=str(dest));rows.append(row);start=time.monotonic()
            try:
                require(case['status']=='passed','E_UPSTREAM','Docker result did not pass')
                ds=next(d for d in lock['datasets'] if d['id']==case['dataset']);method=next(m for m in lock['methods'] if m['id']==case['method'])
                family=method['family'];actual=Path(case['output']);rp=Path(ds['request'])
                cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges',
                    '--cpus','4','--memory','12288m','--tmpfs','/tmp:rw,size=128m','--workdir','/work','-e','HOME=/work','-e','TMPDIR=/work',
                    '-e','OMP_NUM_THREADS=4','-e','OPENBLAS_NUM_THREADS=4']
                for source,target,ro in [(rp.parent,'/inputs',True),(select/'reference','/reference',True),(dest,'/outputs',False),(work,'/work',False),(actual,'/actual',True)]:
                    cmd+=['--mount',f'type=bind,source={source},target={target}'+(',readonly' if ro else '')]
                python='/opt/snap-env/bin/python' if family=='SnapATAC2' else 'python'
                cmd+=['--entrypoint',python,method['image_id']]
                if family=='SnapATAC2':cmd+=['-I']
                if family in ('SingleR','scmap'):
                    cmd+=['/reference/annotation_native_full.py','--request','/inputs/'+rp.name,'--output','/outputs','--method','singler' if family=='SingleR' else 'scmap']
                elif family in ('pydeseq2','edgeR'):
                    core=read_json(actual/'result.json')['outputs']['core']['path']
                    cmd+=['/reference/bulk_design_original.py','--method','pydeseq2' if family=='pydeseq2' else 'edger',
                        '--request','/inputs/'+rp.name,'--actual','/actual/'+core,'--output','/outputs']
                else:
                    require(family in ('Signac','SnapATAC2'),'E_METHOD','Unplanned native reference')
                    script='atac_reference_signac.py' if family=='Signac' else 'atac_reference_snap_canonical.py'
                    cmd+=['/reference/'+script,'/inputs/'+rp.name,'/outputs']
                row['command']=cmd
                with (dest/'runtime.log').open('w',encoding='utf8') as log:
                    r=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=3600)
                row['returncode']=r.returncode;require(r.returncode==0,'E_REFERENCE','Direct original method failed')
                filename='original.tsv' if family in ('SingleR','scmap') else 'reference.tsv'
                row.update(status='passed',reference_sha256=sha256(dest/filename),reference_file=str(dest/filename))
                # Compare both actual runtimes against this one independently fitted
                # original result, without counting it twice as a native fit.
                for observed in [r for r in analysis['runs'] if r['dataset']==case['dataset'] and r['method']==case['method']]:
                    cr=dict(dataset=case['dataset'],method=case['method'],runtime=observed['runtime'],output=observed['output'],reference=str(dest),status='not_run')
                    comparisons.append(cr)
                    try:
                        require(observed['status']=='passed','E_EXECUTION','Runtime result incomplete')
                        if family in ('SingleR','scmap'):
                            comparison=(compare_singler if family=='SingleR' else compare_scmap)(observed['output'],dest)
                        elif family in ('Signac','SnapATAC2'):comparison=compare_atac(observed['output'],dest)
                        else:
                            columns=dict(effect='log2FoldChange',statistic='stat',pvalue='pvalue',padj='padj') if family=='pydeseq2' else dict(effect='logFC',statistic='F',pvalue='PValue',padj='FDR')
                            comparison=native_bulk(observed['output'],dest,columns)
                        cr.update(status='passed',comparison=comparison,reference_sha256=row['reference_sha256'])
                    except Exception as exc:cr.update(status='failed',code=getattr(exc,'code','E_FIDELITY'),error=str(exc))
            except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
            row['elapsed_seconds']=time.monotonic()-start;write_json(out/'report.json',record);print(case['dataset'],case['method'],row['status'],flush=True)
    # Do not lose unexecuted runtime comparisons when an original fit failed.
    keys={(r['dataset'],r['method'],r['runtime']) for r in comparisons}
    for r in analysis['runs']:
        if (r['dataset'],r['method'],r['runtime']) not in keys:
            comparisons.append(dict(dataset=r['dataset'],method=r['method'],runtime=r['runtime'],status='not_run',reason='No passed original reference'))
    record['status']='passed' if len(rows)==6 and len(comparisons)==12 and all(r['status']=='passed' for r in rows+comparisons) else 'incomplete'
    verify_files(lock['files']);write_json(out/'report.json',record)


if __name__=='__main__':main()
