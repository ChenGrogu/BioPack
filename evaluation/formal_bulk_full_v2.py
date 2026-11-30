"""Full published count-cohort calibration with independent upstream references."""
import argparse
import os
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.study import freeze,execute,verify_files

STUDY=Path('D:/BioPack/formal-study-20261125')
SELECT=STUDY/'bulk-selection-02'


def prepare():
    SELECT.mkdir(exist_ok=False);code=SELECT/'reference';code.mkdir()
    for name in ('bulk_design_original.py','bulk_design_original.R'):shutil.copyfile(ROOT/'evaluation'/name,code/name)
    build=STUDY/'bulk-shared-build-01';receipt=read_json(build/'receipt.json');require(receipt['status']=='passed','E_BUILD','Image unavailable')
    methods=[]
    for t in read_json(build/'tools.json')['tools']:
        file=SELECT/(t['tool_id']+'.json');write_json(file,t)
        methods.append(dict(id=t['tool_id'],family=t['package'],contract_id=t['contract_id'],state='delivered',reason=None,bundle=None,
            fixed_tool=str(file),image_id=receipt['image_id'],sif=None,oci_archive=None,conversion_receipt=None,phase='initial'))
    protocol=dict(selection_fixed_before_run=True,metrics_fixed_before_run=True,data_kind='published_real_data',
        limits=dict(cpus=4,memory_mb=12288,timeout_seconds=1800),
        limitations=['Developer-authored full-data calibration; no heldout automatic onboarding claim.',
            'Bottomly uses all 21 mice adjusted for three recorded flowcell experiments.',
            'Mammary comparison uses all six luminal samples and all three states; two biological replicates per state limits inference.',
            'No complete biological truth: significant counts and effect agreement are descriptive, not observed FDR/TPR.',
            'Read count semantics and BioSample mappings checked against ENA and GEO; conflicting older WEHI web description retained.',
            'Original reference uses independently constructed formula model in the same installed software environment.'],
        reference_files={str(p):sha256(p) for p in code.iterdir()},reference_tolerances=dict(rtol=1e-6,atol=1e-8,identities='exact ordered input gene IDs and native nullness/status'),
        build_receipt_sha256=sha256(build/'receipt.json'))
    write_json(SELECT/'protocol.json',protocol)
    datasets=[dict(id=n,contract_id='differential_expression/bulk_design_counts@1.0.0',request=str(STUDY/'bulk-data-05'/n/'request.json'),
        cohort=n,phase='initial',preparation_receipt=str(STUDY/'bulk-data-05'/n/'preparation.json')) for n in ('bottomly_21_mice','mammary_luminal_6')]
    write_json(SELECT/'manifest.json',dict(study_id='bulk_additive_full_development_01',stage='development_full_scale',protocol=str(SELECT/'protocol.json'),
        methods=methods,datasets=datasets,runtimes=[dict(id='docker',backend='docker',helper_image=None)],
        metrics={'differential_expression/bulk_design_counts@1.0.0':dict(entrypoint='biopack.arena_metrics:differential_summary',parameters={'alpha':0.05},assets={})}))
    print(freeze(SELECT/'manifest.json',SELECT/'lock.json'),flush=True)


def reference(attempt):
    report=read_json(STUDY/'bulk-analysis-01/report.json');require(report['status']!='running','E_PROTOCOL','Wait for analyses')
    lock=read_json(SELECT/'lock.json');protocol=read_json(SELECT/'protocol.json');dest=STUDY/f'bulk-references-{attempt:02d}';dest.mkdir(exist_ok=False)
    write_json(dest/'protocol.json',dict(lock_sha256=sha256(SELECT/'lock.json'),reference_files=protocol['reference_files'],driver_sha256=sha256(__file__)))
    rows=[]
    with process.runtime_session():
        for case in report['runs']:
            out=dest/case['dataset']/case['method'];out.mkdir(parents=True);work=out/'work';work.mkdir()
            row=dict(dataset=case['dataset'],method=case['method'],output=str(out),status='not_run');start=time.monotonic()
            try:
                verify_files(lock['files']);verify_files(protocol['reference_files']);require(case['status']=='passed','E_UPSTREAM','Adapter result unavailable')
                ds=next(x for x in lock['datasets'] if x['id']==case['dataset']);m=next(x for x in lock['methods'] if x['id']==case['method']);actual=Path(case['output'])
                cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges','--cpus','4','--memory','12288m',
                    '--tmpfs','/tmp:rw,size=128m','--workdir','/work','-e','HOME=/work','-e','TMPDIR=/work','-e','OMP_NUM_THREADS=4','-e','OPENBLAS_NUM_THREADS=4']
                for src,target,ro in [(Path(ds['request']).parent,'/inputs',True),(SELECT/'reference','/reference',True),(actual,'/actual',True),(out,'/outputs',False),(work,'/work',False)]:
                    cmd+=['--mount',f'type=bind,source={src},target={target}'+(',readonly' if ro else '')]
                core=read_json(actual/'result.json')['outputs']['core']['path']
                cmd+=['--entrypoint','python',m['image_id'],'/reference/bulk_design_original.py','--method','pydeseq2' if m['family']=='pydeseq2' else 'edger',
                    '--request','/inputs/request.json','--actual','/actual/'+core,'--output','/outputs'];row['command']=cmd
                with (out/'runtime.log').open('w',encoding='utf-8') as log:r=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=1800)
                row['returncode']=r.returncode;require(r.returncode==0,'E_REFERENCE','Original call/comparison failed; see log')
                row['comparison']=read_json(out/'comparison.json');row['status']=row['comparison']['status']
            except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
            row['elapsed_seconds']=time.monotonic()-start;rows.append(row);write_json(dest/'report.json',dict(status='running',planned=len(report['runs']),runs=rows))
            print(row['dataset'],row['method'],row['status'],round(row['elapsed_seconds'],1),flush=True)
    write_json(dest/'report.json',dict(status='passed' if all(x['status']=='passed' for x in rows) else 'incomplete',planned=len(report['runs']),runs=rows,formal_heldout=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run','reference']);p.add_argument('--attempt',type=int,default=1);a=p.parse_args()
    os.environ['BIOPACK_JOB_ROOT']=str(STUDY/'runtime-jobs')
    if a.stage=='prepare':prepare()
    elif a.stage=='run':print(execute(SELECT/'lock.json',STUDY/f'bulk-analysis-{a.attempt:02d}'))
    else:reference(a.attempt)
