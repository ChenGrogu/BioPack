"""Full paired cohorts: freeze inputs and native comparison before model fitting."""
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
from multivi_compare import compare

STUDY=Path('D:/BioPack/formal-study-20261125');SELECT=STUDY/'multiome-selection-01'


def prepare():
    SELECT.mkdir(exist_ok=False);code=SELECT/'reference';code.mkdir()
    for name in ('multivi_original_full.py','multivi_compare.py'):shutil.copyfile(ROOT/'evaluation'/name,code/name)
    build=STUDY/'multivi-adapter-build-01';receipt=read_json(build/'receipt.json');require(receipt['status']=='passed','E_BUILD','Image unavailable')
    t=read_json(build/'tools.json')['tools'][0];tool=SELECT/'multivi.json';write_json(tool,t)
    m=dict(id=t['tool_id'],family='MultiVI',contract_id=t['contract_id'],state='delivered',reason=None,bundle=None,fixed_tool=str(tool),image_id=receipt['image_id'],sif=None,oci_archive=None,conversion_receipt=None,phase='initial')
    protocol=dict(selection_fixed_before_run=True,metrics_fixed_before_run=True,data_kind='published_real_data',limits=dict(cpus=4,memory_mb=12288,timeout_seconds=7200),
        limitations=['Development calibration, not automatic heldout onboarding.','All source measured paired cells retained, no artificial missing modalities.','Predeclared >=10% cell prevalence feature selection independently for genes and regions, following scvi preprocessing pattern; exact retained lists recorded.','Native 500 epoch ceiling with early stopping, default learning parameters and 90/10 train/validation split; all cells embedded.','Native ATAC Bernoulli observation uses measured presence; original cut-site counts not relabeled fragments.','No biological accuracy or cross-method ranking claim; source pairing checked for consistency, not independently authenticated.'],
        reference_files={str(p):sha256(p) for p in code.iterdir()},reference_tolerances={'rtol':1e-4,'atol':1e-5,'identities_and_features':'exact'},build_receipt_sha256=sha256(build/'receipt.json'),
        preprocessing_basis='https://docs.scvi-tools.org/en/stable/tutorials/notebooks/use_cases/preprocessing.html')
    write_json(SELECT/'protocol.json',protocol)
    datasets=[dict(id=n,contract_id=t['contract_id'],request=str(STUDY/'multiome-requests-01'/(n+'.json')),cohort=n,phase='initial',preparation_receipt=str(STUDY/'multiome-data-02'/n/'preparation.json')) for n in ('10k_PBMC_Multiome_nextgem_Chromium_X','pbmc_granulocyte_sorted_10k')]
    write_json(SELECT/'manifest.json',dict(study_id='multiome_full_development_01',stage='development_full_scale',protocol=str(SELECT/'protocol.json'),methods=[m],datasets=datasets,runtimes=[dict(id='docker',backend='docker',helper_image=None)],metrics={}))
    print(freeze(SELECT/'manifest.json',SELECT/'lock.json'),flush=True)


def reference(attempt):
    report=read_json(STUDY/'multiome-analysis-01/report.json');require(report['status']!='running','E_PROTOCOL','Wait for analyses')
    lock=read_json(SELECT/'lock.json');protocol=read_json(SELECT/'protocol.json');dest=STUDY/f'multiome-references-{attempt:02d}';dest.mkdir(exist_ok=False);rows=[]
    write_json(dest/'protocol.json',dict(lock_sha256=sha256(SELECT/'lock.json'),reference_files=protocol['reference_files'],driver_sha256=sha256(__file__)))
    with process.runtime_session():
        for case in report['runs']:
            out=dest/case['dataset']/case['method'];out.mkdir(parents=True);work=out/'work';work.mkdir();start=time.monotonic();row=dict(dataset=case['dataset'],method=case['method'],output=str(out),status='not_run')
            try:
                verify_files(lock['files']);verify_files(protocol['reference_files']);require(case['status']=='passed','E_UPSTREAM','Adapter result unavailable')
                ds=next(x for x in lock['datasets'] if x['id']==case['dataset']);m=lock['methods'][0]
                cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges','--cpus','4','--memory','12288m','--tmpfs','/tmp:rw,size=128m','--workdir','/work','-e','HOME=/work','-e','TMPDIR=/work','-e','OMP_NUM_THREADS=4','-e','OPENBLAS_NUM_THREADS=4','-e','PYTHONHASHSEED=17']
                for src,target,ro in [(STUDY/'multiome-data-02'/case['dataset'],'/inputs',True),(Path(ds['request']),'/request.json',True),(SELECT/'reference','/reference',True),(out,'/outputs',False),(work,'/work',False),(work,'/cache',False)]:
                    cmd+=['--mount',f'type=bind,source={src},target={target}'+(',readonly' if ro else '')]
                cmd+=['--entrypoint','python',m['image_id'],'/reference/multivi_original_full.py','/request.json','/outputs'];row['command']=cmd
                with (out/'runtime.log').open('w',encoding='utf8') as log:r=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=7200)
                row['returncode']=r.returncode;require(r.returncode==0,'E_REFERENCE','Original call failed')
                row['comparison']=compare(case['output'],out);row['status']=row['comparison']['status'];row['reference_sha256']=sha256(out/'reference.tsv')
            except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
            row['elapsed_seconds']=time.monotonic()-start;rows.append(row);write_json(dest/'report.json',dict(status='running',planned=len(report['runs']),runs=rows));print(row['dataset'],row['status'],round(row['elapsed_seconds'],1),flush=True)
    write_json(dest/'report.json',dict(status='passed' if all(x['status']=='passed' for x in rows) else 'incomplete',planned=len(report['runs']),runs=rows,formal_heldout=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run','reference']);p.add_argument('--attempt',type=int,default=1);a=p.parse_args();os.environ['BIOPACK_JOB_ROOT']=str(STUDY/'runtime-jobs')
    if a.stage=='prepare':prepare()
    elif a.stage=='run':print(execute(SELECT/'lock.json',STUDY/f'multiome-analysis-{a.attempt:02d}'))
    else:reference(a.attempt)
