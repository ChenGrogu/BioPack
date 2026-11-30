"""ATAC/spatial full-data native SIF replay, with preserved original references."""
import argparse
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json,write_json,sha256,require
from biopack.study import freeze,execute,verify_files
from biopack.packaging.controller import convert_sif

ROOT=Path('D:/BioPack/formal-study-20261125')
HELPER='sha256:b6cfd29a50841ab4d0cf93cf1e1aede560a07262ebdb1ae0c333e25aaa967ae1'
BUILDER='sha256:12b1b490beaba0ecbd7dc8fdac17af0f9eb5d027a6717af66198b4a0fb83b6d1'
GROUPS={'atac':('atac-binary-selection-01','atac-binary-images-01'),
        'spatial':('spatial-selection-02','tangram-full-images-01')}


def references(group):
    refs={};files={}
    reports=['spatial-comparison-02/report.json'] if group=='spatial' else ['atac-binary-references-01/report.json','atac-reference-recovery-01/report.json']
    for name in reports:
        p=ROOT/name;r=read_json(p);files[str(p)]=sha256(p)
        require(r['status']!='running','E_UPSTREAM','Reference job still running')
        for case in r['runs']:
            if case['status']!='passed':continue
            path=Path(case['reference'] if group=='spatial' else case['output'])
            native=path/('reference.h5ad' if group=='spatial' else 'reference.tsv')
            require(sha256(native)==case['reference_sha256'],'E_CHECKSUM','Original result changed')
            files[str(native)]=sha256(native)
            refs[(case['dataset'],case['method'])]=dict(path=str(path),report=str(p),report_sha256=sha256(p),sha256=sha256(native))
    return refs,files


def export(group):
    selection,images=map(lambda n:ROOT/n,GROUPS[group]);lock=read_json(selection/'lock.json');verify_files(lock['files'])
    image_ids={m['image_id'] for m in lock['methods']};require(len(image_ids)==1,'E_IMAGE','Expected one shared method environment')
    images.mkdir(exist_ok=False)
    from biopack import process
    with process.runtime_session():result=convert_sif(next(iter(image_ids)),images,dict(sif_builder_image=BUILDER,build_timeout_seconds=1200,sif_tmpfs_mb=4096))
    write_json(images/'export-replay-receipt.json',dict(source_lock_sha256=sha256(selection/'lock.json'),driver_sha256=sha256(__file__),artifacts=result))
    print(result,flush=True)


def replay(group,attempt):
    selection,images=map(lambda n:ROOT/n,GROUPS[group]);old=read_json(selection/'lock.json');verify_files(old['files'])
    refs,files=references(group)
    for d in old['datasets']:
        for m in old['methods']:
            if d['contract_id']==m['contract_id']:require((d['id'],m['id']) in refs,'E_REFERENCE','Missing completed original comparison')
    setup=ROOT/f'{group}-extra-sif-selection-{attempt:02d}';setup.mkdir(exist_ok=False)
    plan=read_json(selection/'manifest.json');proto=read_json(selection/'protocol.json')
    proto.update(native_reference_files=files,replay_driver_sha256=sha256(__file__),independent_fit_count_increment=0,
        scope='Native SingularityCE 4.6.0 in offline non-root Linux Docker helper; direct host/HPC not run; original failed attempts remain in their reports')
    write_json(setup/'protocol.json',proto);plan.update(study_id=plan['study_id']+f'_sif_{attempt:02d}',protocol=str(setup/'protocol.json'))
    for method in plan['methods']:method.update(sif=str(images/'image.sif'),oci_archive=str(images/'image.docker.tar'),conversion_receipt=str(images/'image-artifacts.json'))
    plan['runtimes']=[dict(id='singularity-helper',backend='singularity',helper_image=HELPER)]
    write_json(setup/'manifest.json',plan);freeze(setup/'manifest.json',setup/'lock.json')
    out=ROOT/f'{group}-extra-sif-analysis-{attempt:02d}';os.environ['BIOPACK_JOB_ROOT']=str(ROOT/'runtime-jobs');execute(setup/'lock.json',out)
    if group=='atac':from atac_compare import compare
    else:from tangram_full_compare import compare
    rows=[]
    for actual in read_json(out/'report.json')['runs']:
        row=dict(dataset=actual['dataset'],method=actual['method'],status='not_run',independent_fit_count_increment=0)
        try:
            verify_files(files);require(actual['status']=='passed','E_EXECUTION','Native SIF analysis failed')
            original=refs[(actual['dataset'],actual['method'])];row['comparison']=compare(actual['output'],original['path']);row.update(status=row['comparison']['status'],original_reference=original)
        except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
        rows.append(row)
    write_json(out/'fidelity.json',dict(status='passed' if all(r['status']=='passed' for r in rows) else 'incomplete',runs=rows,direct_host_hpc='not_run',independent_fit_count_increment=0))
    print('fidelity',sum(r['status']=='passed' for r in rows),'/',len(rows),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('group',choices=GROUPS);p.add_argument('stage',choices=['export','replay']);p.add_argument('--attempt',type=int,default=1);a=p.parse_args()
    if a.stage=='export':export(a.group)
    else:replay(a.group,a.attempt)
