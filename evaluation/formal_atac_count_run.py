"""Two complete BAMs, direct originals, Docker and native SIF; exact comparison."""
from pathlib import Path
import os
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.execution import run
from biopack.packaging.controller import convert_sif
from evaluation import native_container
from evaluation.experiment_storage import run_with_receipt
from evaluation.featurecounts_compare import compare

STUDY=Path('D:/BioPack/formal-study-20261125')
SSD=ROOT/'artifacts/formal-recovery-20261126'


def main():
    out=SSD/'bulk-atac-count-analysis-01';out.mkdir(exist_ok=False)
    selected=SSD/'bulk-atac-count-selection-01/report.json'
    record=dict(status='waiting_for_full_input_validation',runs=[],planned_native_fits=2,planned_adapter_fits=4,
        driver_sha256=sha256(__file__),formal_heldout=False,actual_source='two_complete_GM12878_primary_nuclear_BAMs',
        storage='New native read-only D inputs and verified scheduler copies after measured mount requalification; E scientific outputs. Prior USB incident retained.',
        direct_HPC='not_run',human_expert_control='not_run')
    write_json(out/'report.json',record);tick=time.monotonic()
    try:
        while read_json(selected)['status'] not in ('passed','failed'):
            require(time.monotonic()-tick<3600,'E_UPSTREAM_TIMEOUT','Input preparation did not complete within1h');time.sleep(10)
        sel=read_json(selected);require(sel['status']=='passed','E_INPUT','Complete-BAM request selection failed')
        mount=SSD/'runtime-data-mount-review-02/report.json'
        require(read_json(mount)['status']=='passed_mount_requalification_only','E_RUNTIME_HOST','Requalified data transport required')
        record.update(selection_sha256=sha256(selected),transport_probe_sha256=sha256(mount),status='exporting_image')
        tool=next(t for t in read_json(sel['tools_file'])['tools'] if t['tool_id']=='featurecounts-atac-paired')
        require(sha256(sel['tools_file'])==sel['tools_sha256'],'E_FROZEN','Tool metadata changed')
        images=STUDY/'bulk-atac-chain-images-01';images.mkdir(exist_ok=False)
        builder=read_json(STUDY/'bounded-sif-calibration-01/report.json')['builder_image_id']
        helper='sha256:b6cfd29a50841ab4d0cf93cf1e1aede560a07262ebdb1ae0c333e25aaa967ae1'
        job_root=STUDY/'bulk-atac-count-jobs-01';os.environ['BIOPACK_JOB_ROOT']=str(job_root)
        with process.runtime_session():
            assets=convert_sif(sel['adapter_image_id'],images,dict(sif_builder_image=builder,sif_tmpfs_mb=4096,build_timeout_seconds=1800))
            record['artifacts']=assets;record['artifact_folder']=str(images);write_json(out/'report.json',record)
            require(assets['sif']['status']=='passed','E_BUILD','Native SIF conversion failed')
            record['status']='running';write_json(out/'report.json',record)
            for case in sel['runs']:
                req_path=Path(case['request']);require(sha256(req_path)==case['request_sha256'],'E_FROZEN','Public request changed')
                req=read_json(req_path);name=case['file_id'];native=out/name/'native';native.mkdir(parents=True)
                work=native/'work';work.mkdir()
                row=dict(file_id=name,stage='independent_original',status='running',output=str(native),request_sha256=case['request_sha256'])
                record['runs'].append(row);write_json(out/'report.json',record);start=time.monotonic()
                try:
                    for path,expected in sel['reference_files'].items():require(sha256(path)==expected,'E_FROZEN','Reference/comparator changed')
                    code=Path(next(iter(sel['reference_files']))).parent
                    cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cpus','1','--memory','2048m',
                        '--cap-drop','ALL','--security-opt','no-new-privileges','--tmpfs','/tmp:rw,size=128m','--workdir','/work']
                    for src,target,ro in [(code,'/reference',True),(req_path,'/request.json',True),
                        (Path(req['inputs']['alignment']['path']),'/input.bam',True),(Path(req['inputs']['regions']['path']),'/regions.bed',True),
                        (native,'/outputs',False),(work,'/work',False)]:
                        cmd+=['--mount',f'type=bind,source={src},target={target}'+(',readonly' if ro else '')]
                    cmd+=['--entrypoint','python',sel['native_image_id'],'/reference/featurecounts_original_full.py','/request.json','/input.bam','/regions.bed','/outputs']
                    with (native/'runtime.log').open('w',encoding='utf8') as log:z=native_container.run(cmd,log,3600,row)
                    row['returncode']=z.returncode;require(z.returncode==0,'E_REFERENCE','Independent native counts failed')
                    row.update(status='passed',receipt_sha256=sha256(native/'receipt.json'))
                except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
                row['elapsed_seconds']=time.monotonic()-start;write_json(out/'report.json',record)
                for backend in ('docker','singularity'):
                    dest=out/name/backend;entry=dict(file_id=name,stage='adapter',runtime=backend,request_sha256=case['request_sha256'],
                        status='running',output=str(dest),runtime_scope='docker_linux' if backend=='docker' else 'native_SingularityCE4.6_in_nonroot_offline_helper')
                    record['runs'].append(entry);write_json(out/'report.json',record);start=time.monotonic()
                    try:
                        require(row['status']=='passed','E_REFERENCE','No passing original counts; no success substitution')
                        result=run_with_receipt(run,job_root,tool['tool_id'],req_path,dest,backend,
                            image=sel['adapter_image_id'] if backend=='docker' else str(images/'image.sif'),tool_record=tool,
                            runtime_helper=helper if backend=='singularity' else None)
                        require(result['status']=='passed','E_EXECUTION',str(result.get('errors',[])))
                        entry.update(status='passed',comparison=compare(dest,native),result_sha256=sha256(dest/'result.json'))
                    except Exception as exc:entry.update(status='failed',code=getattr(exc,'code','E_EXECUTION'),error=str(exc))
                    entry['elapsed_seconds']=time.monotonic()-start;write_json(out/'report.json',record)
                    print(name,backend,entry['status'],flush=True)
        record['status']='passed' if len(record['runs'])==6 and all(r['status']=='passed' for r in record['runs']) else 'incomplete'
    except Exception as exc:record.update(status='blocked',error=str(exc),code=getattr(exc,'code','E_EXECUTION'))
    write_json(out/'report.json',record);print(record['status'],flush=True)


if __name__=='__main__':main()
