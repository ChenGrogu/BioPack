"""Full real-cohort development calibration; heldout onboarding is separate."""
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
from singler_compare import compare as compare_singler
from scmap_compare import compare as compare_scmap

STUDY=Path('D:/BioPack/formal-study-20261125')
INPUT=STUDY/'annotation-data-02'
BUILD=STUDY/'scrna-shared-build-03'
SELECTION=STUDY/'annotation-selection-02'


def prepare():
    SELECTION.mkdir(exist_ok=False)
    receipt=read_json(BUILD/'receipt.json');require(receipt['status']=='passed','E_BUILD','Shared environment unavailable')
    code=SELECTION/'reference';code.mkdir()
    for name in ('annotation_native_full.py','annotation_native_full.R','singler_compare.py','scmap_compare.py'):
        shutil.copyfile(ROOT/'evaluation'/name,code/name)
    assets=read_json(INPUT/'metric-assets.json')
    for item in assets.values():item['path']=str(STUDY/item['path'].removeprefix('/study/'))
    methods=[]
    for tool in read_json(BUILD/'tools.json')['tools']:
        file=SELECTION/(tool['tool_id']+'.json');write_json(file,tool)
        methods.append(dict(id=tool['tool_id'],family='SingleR' if tool['tool_id'].startswith('singler') else 'scmap',
            contract_id=tool['contract_id'] if 'contract_id' in tool else tool['contracts'][0],state='delivered',reason=None,
            bundle=None,fixed_tool=str(file),image_id=receipt['image_id'],sif=None,oci_archive=None,conversion_receipt=None,phase='initial'))
    protocol=dict(selection_fixed_before_run=True,metrics_fixed_before_run=True,data_kind='published_real_data',
        limits=dict(cpus=4,memory_mb=12288,timeout_seconds=3600),
        limitations=['Development calibration with developer-authored adapters; not heldout automatic success.',
            'Reference Baron donors 1-3; full eligible Muraro and Segerstolpe cohorts. Predeclared label-blind QC and feature intersection.',
            'Agreement with published annotations is not complete biological truth; missing labels stay unavailable.',
            'Third Baron donor-4 query reserved for subsequent dataset-increment experiment.',
            'Independent original calls use the same pinned software environment, not independently rebuilt installations.'],
        fidelity=dict(rtol=1e-10,atol=1e-12,identity='exact ordered objects, labels and nullness; native score and feature diagnostics'),
        reference_files={str(p):sha256(p) for p in code.iterdir()},build_receipt_sha256=sha256(BUILD/'receipt.json'),
        source_preparation_sha256=sha256(INPUT/'preparation.json'),random_seed=17)
    write_json(SELECTION/'protocol.json',protocol)
    datasets=[dict(id=name,contract_id='cell_annotation/reference_transfer@2.0.0',request=str(INPUT/'method-inputs'/name/'request.json'),
        cohort=name,phase='initial',preparation_receipt=str(INPUT/'preparation.json')) for name in ('muraro_all_donors','segerstolpe_all_donors')]
    write_json(SELECTION/'manifest.json',dict(study_id='full_pancreas_development_02',stage='development_full_scale',protocol=str(SELECTION/'protocol.json'),
        methods=methods,datasets=datasets,runtimes=[dict(id='docker',backend='docker',helper_image=None)],
        metrics={'cell_annotation/reference_transfer@2.0.0':dict(entrypoint='biopack.annotation_evaluation:annotation_agreement',parameters={'truth_asset':'truth_index'},assets=assets)}))
    print(freeze(SELECTION/'manifest.json',SELECTION/'lock.json'),flush=True)


def references(attempt):
    analysis=STUDY/'annotation-analysis-02';report=read_json(analysis/'report.json')
    require(report['status']!='running','E_PROTOCOL','Analysis must finish before independent comparisons')
    lock=read_json(SELECTION/'lock.json');protocol=read_json(SELECTION/'protocol.json')
    dest=STUDY/f'annotation-references-{attempt:02d}';dest.mkdir(exist_ok=False)
    write_json(dest/'protocol.json',dict(lock_sha256=sha256(SELECTION/'lock.json'),reference_files=protocol['reference_files'],
        driver_sha256=sha256(__file__),reference_feedback_to_adapter=False))
    rows=[]
    with process.runtime_session():
        for case in report['runs']:
            out=dest/case['dataset']/case['method'];out.mkdir(parents=True);work=out/'work';work.mkdir()
            row=dict(dataset=case['dataset'],method=case['method'],output=str(out),status='not_run');start=time.monotonic()
            try:
                verify_files(lock['files']);verify_files(protocol['reference_files'])
                require(case['status']=='passed','E_UPSTREAM','No accepted adapter output; retain failed denominator')
                ds=next(x for x in lock['datasets'] if x['id']==case['dataset']);method=next(x for x in lock['methods'] if x['id']==case['method'])
                cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges',
                    '--cpus','4','--memory','12288m','--tmpfs','/tmp:rw,size=128m','--workdir','/work','-e','HOME=/work','-e','TMPDIR=/work','-e','OMP_NUM_THREADS=4','-e','OPENBLAS_NUM_THREADS=4']
                for src,target,ro in [(Path(ds['request']).parent,'/inputs',True),(SELECTION/'reference','/reference',True),(out,'/outputs',False),(work,'/work',False)]:
                    cmd+=['--mount',f'type=bind,source={src},target={target}'+(',readonly' if ro else '')]
                cmd+=['--entrypoint','python',method['image_id'],'/reference/annotation_native_full.py','--request','/inputs/request.json','--output','/outputs','--method','singler' if method['family']=='SingleR' else 'scmap']
                row['command']=cmd
                with (out/'runtime.log').open('w',encoding='utf-8') as log:result=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=3600)
                row['returncode']=result.returncode;require(result.returncode==0,'E_REFERENCE','Original method failed; see preserved log')
                row['comparison']=(compare_singler if method['family']=='SingleR' else compare_scmap)(case['output'],out)
                row['status']=row['comparison']['status']
            except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
            row['elapsed_seconds']=time.monotonic()-start;rows.append(row)
            write_json(dest/'report.json',dict(status='running',planned=len(report['runs']),runs=rows))
            print(row['dataset'],row['method'],row['status'],round(row['elapsed_seconds'],1),flush=True)
    write_json(dest/'report.json',dict(status='passed' if all(x['status']=='passed' for x in rows) else 'incomplete',planned=len(report['runs']),runs=rows,formal_heldout=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','run','reference']);p.add_argument('--attempt',type=int,default=1);a=p.parse_args()
    os.environ['BIOPACK_JOB_ROOT']=str(STUDY/'runtime-jobs')
    if a.stage=='prepare':prepare()
    elif a.stage=='run':print(execute(SELECTION/'lock.json',STUDY/f'annotation-analysis-{a.attempt:02d}'))
    else:references(a.attempt)
