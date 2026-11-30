"""Prospective common-region counts on two complete GM12878 biological BAMs.

This is method validation, not the later four-sample condition-effect analysis.
All region-selection sources and independent-count comparators freeze before fit.
"""
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.validation import validate_inputs
from evaluation import native_container


def main():
    study=Path('D:/BioPack/formal-study-20261125');ssd=ROOT/'artifacts/formal-recovery-20261126'
    out=ssd/'bulk-atac-count-selection-01';out.mkdir(exist_ok=False)
    build=read_json(ssd/'bulk-atac-chain-build-02/report.json');require(build['status']=='passed','E_BUILD','Fixed native CLI adapter image required')
    refs=read_json(ssd/'macs3-heldout-original-references-03/report.json');require(refs['status']=='passed','E_REFERENCE','Two full native peak sets required')
    code=out/'reference';code.mkdir()
    for name in ('atac_peak_union_original.py','featurecounts_original_full.py','featurecounts_compare.py'):
        shutil.copyfile(ROOT/'evaluation'/name,code/name)
    union=out/'union';union.mkdir();inputs=out/'peaks';inputs.mkdir();sources=[]
    for row in refs['runs']:
        p=Path(row['output'])/'native_peaks.narrowPeak';expected=row['receipt']['native_peaks_sha256']
        require(sha256(p)==expected,'E_CHECKSUM','Native peaks changed')
        target=inputs/(row['file_id']+'.narrowPeak');shutil.copyfile(p,target)
        sources.append(dict(sample_id=row['file_id'],container_path='/peaks/'+target.name,sha256=expected,source=str(p)))
    write_json(out/'union-inputs.json',dict(assembly='GRCh38',sources=sources))
    record=dict(status='preparing_union',runs=[],full_input_bams=2,scientific_fits='not_run',formal_heldout=False,
        driver_sha256=sha256(__file__),reference_files={str(p):sha256(p) for p in code.iterdir()})
    write_json(out/'report.json',record)
    try:
        with process.runtime_session():
            command=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cpus','1','--memory','512m',
                '--cap-drop','ALL','--security-opt','no-new-privileges','--tmpfs','/tmp:rw,size=128m']
            for src,target,ro in [(code,'/code',True),(inputs,'/peaks',True),(out/'union-inputs.json','/manifest.json',True),(union,'/outputs',False)]:
                command+=['--mount',f'type=bind,source={src},target={target}'+(',readonly' if ro else '')]
            command+=['--entrypoint','python',build['parent_image_id'],'/code/atac_peak_union_original.py','/manifest.json','/outputs']
            with (out/'union.log').open('w',encoding='utf8') as log:r=native_container.run(command,log,300,record)
            require(r.returncode==0,'E_REFERENCE','Original interval union failed')
        receipt=read_json(union/'receipt.json');record['union']=receipt
        requests=out/'requests';requests.mkdir()
        for source in sources:
            name=source['sample_id'];req=read_json(study/'bulk-atac-requests-02'/(name+'.json'))
            req['contract_id']='region_quantification/bulk_paired_fragment_overlaps@1.0.0'
            req['parameters']={};req['execution'].update(cpus=1,memory_mb=2048,timeout_seconds=3600)
            req['inputs']['regions']=dict(path=str(union/'regions.bed'),sha256=receipt['files']['regions.bed'],format='bed',semantic_type='genomic_intervals',
                assembly='GRCh38',species=req['inputs']['alignment']['species'],region_set_version=receipt['region_set_version'],source='Two complete MACS3 native GM12878 peak sets; source_mapping.tsv',
                source_version=sha256(out/'union-inputs.json'),coordinates='0-based-half-open',chromosome_style='chr')
            for d in req['inputs'].values():d['path']=Path(d['path']).as_posix()
            path=requests/(name+'.json');write_json(path,req)
            _,loaded=validate_inputs(req,path.parent);del loaded
            record['runs'].append(dict(file_id=name,request=str(path),request_sha256=sha256(path),status='passed_input_validation'))
            write_json(out/'report.json',record)
        record.update(status='passed',adapter_image_id=build['image_id'],native_image_id=build['parent_image_id'],
            tools_file=str(ssd/'bulk-atac-chain-build-02/tools.json'),tools_sha256=sha256(ssd/'bulk-atac-chain-build-02/tools.json'),
            reference_comparison='exact region IDs, integer counts and full native unassigned-reason summary; no numeric tolerance',
            selection_scope='Complete GM12878 BAMs and union of all peaks from these inputs; not condition-effect evidence; four-BAM chain remains pending')
    except Exception as exc:record.update(status='failed',error=str(exc),code=getattr(exc,'code','E_PREPARATION'))
    write_json(out/'report.json',record);print(record['status'],flush=True)


if __name__=='__main__':main()
