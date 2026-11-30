"""Serial large-memory analyses with separate append-only stage receipts.

This is a bounded batch of authorized experiments, not a recurring automation.
Earlier interrupted results and frozen scientific comparisons remain unchanged.
"""
from pathlib import Path
import os
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json,write_json,sha256,require
from biopack.study import execute,verify_files,freeze
from biopack import process

STUDY=Path('D:/BioPack/formal-study-20261125')


def atac_sif():
    from formal_extra_replay import references
    from atac_compare import compare
    select=STUDY/'atac-extra-sif-selection-02';out=STUDY/'atac-extra-sif-analysis-02'
    execute(select/'lock.json',out);refs,files=references('atac');rows=[]
    for actual in read_json(out/'report.json')['runs']:
        row=dict(dataset=actual['dataset'],method=actual['method'],status='not_run',independent_fit_count_increment=0)
        try:
            verify_files(files);require(actual['status']=='passed','E_EXECUTION','Native SIF failed')
            ref=refs[(actual['dataset'],actual['method'])];row.update(comparison=compare(actual['output'],ref['path']),original_reference=ref,status='passed')
        except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
        rows.append(row)
    write_json(out/'fidelity.json',dict(status='passed' if all(r['status']=='passed' for r in rows) else 'incomplete',runs=rows,direct_host_hpc='not_run'))


def pycis():
    from formal_pycistopic_references import main
    main(attempt=3,memory_mb=12288)


def macs3_native():
    from formal_macs3_references import main
    main(request_folder='macs3-heldout-reference-selection-01',output_folder='macs3-heldout-original-references-03')


def multivi_native():
    import formal_recover_case as recovery
    recovery.GROUPS['multiome']=('multiome-selection-02','multiome-analysis-02',7200)
    report=STUDY/'multiome-analysis-02/report.json';rows=read_json(report)['runs']
    for i,r in enumerate(rows):
        if r['status']=='passed':
            recovery.recover('multiome','reference',r['dataset'],r['method'],i+2,str(report))


def multivi_sif():
    from biopack.packaging.controller import convert_sif
    from multivi_compare import compare
    from formal_extra_replay import HELPER
    bounded=read_json(STUDY/'bounded-sif-calibration-01/report.json')
    require(bounded['status']=='passed','E_SIF','Bounded converter calibration must pass')
    builder=bounded['builder_image_id']
    selection=STUDY/'multiome-selection-02';lock=read_json(selection/'lock.json');verify_files(lock['files'])
    images=STUDY/'multivi-full-images-01';images.mkdir(exist_ok=False)
    with process.runtime_session():
        exported=convert_sif(lock['methods'][0]['image_id'],images,dict(sif_builder_image=builder,build_timeout_seconds=1800,sif_tmpfs_mb=4096))
    require(exported['sif']['status']=='passed','E_SIF','Native SIF conversion incomplete')
    setup=STUDY/'multiome-sif-selection-01';setup.mkdir(exist_ok=False)
    proto=read_json(selection/'protocol.json');plan=read_json(selection/'manifest.json')
    native={};files={}
    for i in range(2,4):
        report=STUDY/f'multiome-reference-recovery-{i:02d}/report.json'
        if not report.exists():continue
        for r in read_json(report)['runs']:
            if r['status']=='passed':
                original=Path(r['output']);native[(r['dataset'],r['method'])]=str(original)
                files[str(original/'reference.tsv')]=r['reference_sha256']
    proto.update(native_reference_files=files,scope='Native SingularityCE4.6.0 in offline non-root Linux helper; direct HPC not run')
    write_json(setup/'protocol.json',proto);plan.update(study_id='multivi_full_native_sif_01',protocol=str(setup/'protocol.json'))
    for m in plan['methods']:m.update(sif=str(images/'image.sif'),oci_archive=str(images/'image.docker.tar'),conversion_receipt=str(images/'image-artifacts.json'))
    plan['runtimes']=[dict(id='singularity-helper',backend='singularity',helper_image=HELPER)]
    write_json(setup/'manifest.json',plan);freeze(setup/'manifest.json',setup/'lock.json')
    out=STUDY/'multiome-sif-analysis-01';execute(setup/'lock.json',out);rows=[]
    for r in read_json(out/'report.json')['runs']:
        row=dict(dataset=r['dataset'],method=r['method'],status='not_run')
        try:
            require(r['status']=='passed','E_EXECUTION','Native SIF failed');ref=native.get((r['dataset'],r['method']))
            require(ref is not None,'E_REFERENCE_MISSING','No passing independent original result');verify_files(files)
            row.update(status='passed',comparison=compare(r['output'],ref),reference=ref)
        except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
        rows.append(row)
    write_json(out/'fidelity.json',dict(status='passed' if all(r['status']=='passed' for r in rows) else 'incomplete',runs=rows,direct_host_hpc='not_run'))


def main():
    out=STUDY/'serial-recovery-batch-02';out.mkdir(exist_ok=False)
    os.environ['BIOPACK_JOB_ROOT']=str(STUDY/'runtime-jobs')
    # The primary fits and native scPred finish before memory-heavy references.
    gates=[STUDY/'multiome-analysis-02/report.json',STUDY/'scpred-original-references-02/report.json',STUDY/'experiment-calibration-03/full.supervisor.json',
           STUDY/'fragment-qc-original-references-01/report.json',STUDY/'arena-added-references-01/report.json']
    record=dict(status='waiting_for_active_analyses',driver_sha256=sha256(__file__),gates=list(map(str,gates)),
        stages=[],scientific_parameters_changed=False,unrelated_jobs_stopped=False,formal_heldout=False)
    write_json(out/'batch.json',record)
    start=time.monotonic()
    while not all(p.exists() and read_json(p).get('status') not in ('running','waiting') for p in gates):
        require(time.monotonic()-start<21600,'E_UPSTREAM_TIMEOUT','Active analyses did not finish within6hours; do not start competing high-memory fits')
        time.sleep(10)
    for name,fn in [('macs3_original_disk_cache',macs3_native),('atac_native_sif',atac_sif),('pycistopic_original_12g',pycis),('multivi_original',multivi_native),('multivi_native_sif',multivi_sif)]:
        row=dict(stage=name,status='running');record['stages'].append(row);record['status']='running';write_json(out/'batch.json',record);tick=time.monotonic()
        try:fn();row['status']='finished_check_stage_reports'
        except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_EXECUTION'),error=str(exc))
        row['elapsed_seconds']=time.monotonic()-tick;write_json(out/'batch.json',record);print(name,row['status'],flush=True)
    record['status']='finished_check_stage_reports';write_json(out/'batch.json',record)


if __name__=='__main__':main()
