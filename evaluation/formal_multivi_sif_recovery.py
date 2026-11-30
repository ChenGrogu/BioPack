"""Native SIF replay of both complete paired captures, after direct originals."""
from pathlib import Path
import os
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.packaging.controller import convert_sif
from biopack.arena import archive_source_ids
from biopack.execution import run
from evaluation.experiment_storage import run_with_receipt
from evaluation.multivi_compare import compare

STUDY=Path('D:/BioPack/formal-study-20261125')
SSD=ROOT/'artifacts/formal-recovery-20261126'


def main():
    out=SSD/'multiome-sif-recovery-02';out.mkdir(exist_ok=False)
    lock=read_json(STUDY/'multiome-selection-02/lock.json');method=lock['methods'][0]
    record=dict(status='exporting_original_image',runs=[],planned=2,driver_sha256=sha256(__file__),
        source_lock_sha256=sha256(STUDY/'multiome-selection-02/lock.json'),image_id=method['image_id'],
        original_algorithm_modified=False,independent_native_fit_count_increment=0,formal_heldout=False,direct_host_hpc='not_run')
    write_json(out/'report.json',record)
    try:
        refs_path=SSD/'multiome-original-references-03/report.json'
        require(refs_path.exists() and read_json(refs_path)['status']=='passed','E_REFERENCE','Serial original fits must complete before this conversion')
        images=STUDY/'multiome-images-02';images.mkdir(exist_ok=False)
        prior=STUDY/'multiome-images-01'
        exported=read_json(prior/'export.json')
        require(exported['image_id']==method['image_id'] and sha256(prior/'image.docker.tar')==exported['sha256'],'E_IMAGE','Prior OCI source differs')
        for name in ('image.docker.tar','export.json'):shutil.copyfile(prior/name,images/name)
        record['oci_reused_from']=str(prior)
        builder=read_json(STUDY/'bounded-sif-calibration-01/report.json')['builder_image_id']
        helper='sha256:b6cfd29a50841ab4d0cf93cf1e1aede560a07262ebdb1ae0c333e25aaa967ae1'
        with process.runtime_session():
            assets=convert_sif(method['image_id'],images,dict(sif_builder_image=builder,sif_tmpfs_mb=4096,build_timeout_seconds=1800))
        record['artifacts']=assets;record['artifact_folder']=str(images)
        require(assets['sif']['status']=='passed','E_BUILD','Native SIF conversion failed')
        _,identities=archive_source_ids(images/'image.docker.tar')
        require(method['image_id'] in identities,'E_IMAGE','OCI archive does not identify original adapter image')
        active=out/'image.sif';shutil.copyfile(images/'image.sif',active)
        require(sha256(active)==assets['sif']['sha256'],'E_CHECKSUM','Internal SSD SIF copy differs')
        record['active_sif']=dict(path=str(active),sha256=sha256(active),bytes=active.stat().st_size)
        record['status']='waiting_for_original_and_cgs_fits';write_json(out/'report.json',record)
        gates=[refs_path,SSD/'pycistopic-original-references-06/report.json']
        start=time.monotonic()
        while not all(p.exists() and read_json(p)['status'] in ('passed','failed','incomplete','blocked') for p in gates):
            require(time.monotonic()-start<43200,'E_UPSTREAM_TIMEOUT','Twelve-hour finite prerequisite wait exceeded');time.sleep(10)
        refs=read_json(gates[0]);require(refs['status']=='passed','E_REFERENCE','Both original full fits and frozen comparisons required')
        record['reference_report_sha256']=sha256(gates[0])
        record['status']='running';write_json(out/'report.json',record)
        job_root=ROOT/'.runtime/formal-multivi-sif-jobs-20261126';os.environ['BIOPACK_JOB_ROOT']=str(job_root)
        with process.runtime_session():
            for ds in lock['datasets']:
                dest=out/ds['id'];tick=time.monotonic()
                row=dict(dataset=ds['id'],status='running',output=str(dest),request_sha256=ds['request_sha256'],
                    runtime='singularity',runtime_scope='Native SingularityCE4.6 in nonroot offline Linux Docker helper')
                record['runs'].append(row);write_json(out/'report.json',record)
                try:
                    require(sha256(ds['request'])==ds['request_sha256'],'E_FROZEN','Frozen public request changed')
                    require(sha256(active)==assets['sif']['sha256'],'E_IMAGE','SIF changed')
                    result=run_with_receipt(run,job_root,method['tool_record']['tool_id'],ds['request'],dest,'singularity',
                        image=str(active),tool_record=method['tool_record'],runtime_helper=helper)
                    require(result['status']=='passed','E_EXECUTION',str(result.get('errors',[])))
                    ref=next(r for r in refs['runs'] if r['dataset']==ds['id'])
                    require(sha256(Path(ref['output'])/'reference.tsv')==ref['reference_sha256'],'E_FROZEN','Independent original result changed')
                    row.update(status='passed',comparison=compare(dest,ref['output']),result_sha256=sha256(dest/'result.json'))
                except Exception as exc:row.update(status='failed',error=str(exc),code=getattr(exc,'code','E_EXECUTION'))
                row['elapsed_seconds']=time.monotonic()-tick;write_json(out/'report.json',record)
                print(ds['id'],row['status'],flush=True)
        record['status']='passed' if all(r['status']=='passed' for r in record['runs']) and len(record['runs'])==2 else 'incomplete'
    except Exception as exc:record.update(status='blocked',error=str(exc),code=getattr(exc,'code','E_RUNTIME'))
    write_json(out/'report.json',record)


if __name__=='__main__':main()
