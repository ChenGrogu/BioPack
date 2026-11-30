"""Metadata-only CLI bridge recovery; requests/native references unchanged."""
from pathlib import Path
import os
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.execution import run
from biopack.packaging.controller import convert_sif
from evaluation.experiment_storage import run_with_receipt
from evaluation.featurecounts_compare import compare


def main():
    ssd=ROOT/'artifacts/formal-recovery-20261126';study=Path('D:/BioPack/formal-study-20261125')
    out=ssd/'bulk-atac-count-analysis-03';out.mkdir(exist_ok=False)
    record=dict(status='waiting_for_original_attempt_to_finish',runs=[],planned=4,driver_sha256=sha256(__file__),
        repair='Native subread executable uses protocol bridge metadata and original_package; adapter asserts actual featureCounts2.0.8. No Python distribution named subread is fabricated.',
        previous_attempt=str(ssd/'bulk-atac-count-analysis-01/report.json'),algorithm_modified=False,
        request_changes=False,independent_fit_count_increment=0,formal_heldout=False)
    write_json(out/'report.json',record);tick=time.monotonic()
    try:
        prior=ssd/'bulk-atac-count-analysis-01/report.json'
        while read_json(prior)['status'] not in ('passed','failed','incomplete','blocked'):
            require(time.monotonic()-tick<14400,'E_UPSTREAM_TIMEOUT','Bounded4h wait exceeded');time.sleep(10)
        sel=read_json(ssd/'bulk-atac-count-selection-01/report.json');previous=read_json(prior)
        native={r['file_id']:r for r in previous['runs'] if r['stage']=='independent_original'}
        recovered=read_json(ssd/'bulk-atac-count-original-recovery-01/report.json')
        require(recovered['status']=='passed','E_REFERENCE','Interrupted second original count needs a new independent run')
        for row in recovered['runs']:native[row['file_id']]=row
        require(len(native)==2 and all(r['status']=='passed' for r in native.values()),'E_REFERENCE','Two complete original references required')
        build=read_json(ssd/'bulk-atac-chain-build-03/report.json');require(build['status']=='passed','E_BUILD','Fixed descriptor image missing')
        tool=next(t for t in read_json(ssd/'bulk-atac-chain-build-03/tools.json')['tools'] if t['tool_id']=='featurecounts-atac-paired')
        for path,expected in sel['reference_files'].items():require(sha256(path)==expected,'E_FROZEN','Original reference/comparator changed')
        record.update(selection_sha256=sha256(ssd/'bulk-atac-count-selection-01/report.json'),previous_report_sha256=sha256(prior),
            new_build_report_sha256=sha256(ssd/'bulk-atac-chain-build-03/report.json'),status='exporting_fixed_descriptor_image')
        write_json(out/'report.json',record)
        images=study/'bulk-atac-chain-images-02';images.mkdir(exist_ok=False)
        builder=read_json(study/'bounded-sif-calibration-01/report.json')['builder_image_id']
        helper='sha256:b6cfd29a50841ab4d0cf93cf1e1aede560a07262ebdb1ae0c333e25aaa967ae1'
        job_root=study/'bulk-atac-count-jobs-02';os.environ['BIOPACK_JOB_ROOT']=str(job_root)
        with process.runtime_session():
            assets=convert_sif(build['image_id'],images,dict(sif_builder_image=builder,sif_tmpfs_mb=4096,build_timeout_seconds=1800))
            record.update(artifacts=assets,artifact_folder=str(images),status='running');write_json(out/'report.json',record)
            require(assets['sif']['status']=='passed','E_BUILD','SIF conversion failed')
            for case in sel['runs']:
                require(sha256(case['request'])==case['request_sha256'],'E_FROZEN','Byte-identical request required')
                ref=native[case['file_id']];require(sha256(Path(ref['output'])/'receipt.json')==ref['receipt_sha256'],'E_FROZEN','Original receipt changed')
                for backend in ('docker','singularity'):
                    dest=out/case['file_id']/backend;start=time.monotonic()
                    row=dict(file_id=case['file_id'],runtime=backend,status='running',output=str(dest),request_sha256=case['request_sha256'],
                        image_id=build['image_id'],original_output=ref['output'],runtime_scope='docker_linux' if backend=='docker' else 'native_SingularityCE4.6_in_nonroot_offline_helper')
                    record['runs'].append(row);write_json(out/'report.json',record)
                    try:
                        result=run_with_receipt(run,job_root,tool['tool_id'],case['request'],dest,backend,
                            image=build['image_id'] if backend=='docker' else str(images/'image.sif'),tool_record=tool,
                            runtime_helper=helper if backend=='singularity' else None)
                        require(result['status']=='passed','E_EXECUTION',str(result.get('errors',[])))
                        row.update(status='passed',comparison=compare(dest,ref['output']),result_sha256=sha256(dest/'result.json'))
                    except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_EXECUTION'),error=str(exc))
                    row['elapsed_seconds']=time.monotonic()-start;write_json(out/'report.json',record);print(case['file_id'],backend,row['status'],flush=True)
        record['status']='passed' if len(record['runs'])==4 and all(r['status']=='passed' for r in record['runs']) else 'incomplete'
    except Exception as exc:record.update(status='blocked',error=str(exc),code=getattr(exc,'code','E_EXECUTION'))
    write_json(out/'report.json',record)


if __name__=='__main__':main()
