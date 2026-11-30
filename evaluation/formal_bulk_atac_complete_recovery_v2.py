"""Explicit development recovery after complete-pair accounting failure.

Existing frozen trials finish first. The counting program, requests and original
comparators stay unchanged; a new wrapper rejects incomplete read accounting.
"""
from pathlib import Path
from datetime import datetime,timezone
import copy
import os
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.execution import run
from biopack.validation import validate_inputs
from biopack.packaging.controller import convert_sif
from evaluation.formal_serial_recovery_v3 import idle
from evaluation.formal_bulk_atac_full_chain import native
from evaluation.formal_macs3_ssd_references import stage
from evaluation.experiment_storage import run_with_receipt
from evaluation.featurecounts_compare import compare

SSD=ROOT/'artifacts/formal-recovery-20261126'
STUDY=Path('D:/BioPack/formal-study-20261125')
HELPER='sha256:b6cfd29a50841ab4d0cf93cf1e1aede560a07262ebdb1ae0c333e25aaa967ae1'


def main():
    out=SSD/'bulk-atac-complete-recovery-03';out.mkdir(exist_ok=False)
    old=SSD/'bulk-atac-full-chain-01';original=read_json(old/'protocol.json')
    code=out/'code';code.mkdir()
    for path,expected in original['code'].items():
        require(sha256(path)==expected,'E_FROZEN','Previous original-method code changed')
        shutil.copyfile(path,code/Path(path).name)
    guard=out/'complete_featurecounts_adapter.py'
    shutil.copyfile(ROOT/'adapters/featurecounts_complete_v2/adapter.py',guard)
    frozen={str(p):sha256(p) for p in code.iterdir()}
    frozen.update({str(guard):sha256(guard),str(old/'report.json'):sha256(old/'report.json'),
                   str(ROOT/'evaluation/formal_bulk_atac_full_chain.py'):sha256(ROOT/'evaluation/formal_bulk_atac_full_chain.py'),
                   str(ROOT/'evaluation/featurecounts_compare.py'):sha256(ROOT/'evaluation/featurecounts_compare.py')})
    immutable=[old/'union-inputs.json',SSD/'bulk-atac-chain-build-03/report.json',SSD/'bulk-atac-chain-build-03/tools.json']
    immutable += [p for p in (old/'union').iterdir() if p.is_file()]
    immutable += list((old/'count-requests').glob('*.json'))
    for sample in ('ENCFF128WZG','ENCFF534DCE'):
        immutable += [old/'counts'/sample/'original'/name for name in ('receipt.json','reference.tsv','reference.tsv.summary','native.saf')]
    frozen.update({str(p):sha256(p) for p in immutable})
    protocol=dict(**{k:v for k,v in original.items() if k not in ('driver_sha256','code')},
        driver_sha256=sha256(__file__),files=frozen,created_utc=datetime.now(timezone.utc).isoformat(),
        new_counter_adapter_version='0.2.1-complete-input',algorithm_changed=False,
        changed='Retain full samtools flag accounting and unchanged featureCounts; decode only ASCII version header, preserve raw metadata bytes; E runtime staging',
        compatibility_fix='Prior guard failed decoding non-UTF-8 samtools compiler metadata before counting; scientific data decoding remains strict',
        manual_intervention='Developer-authored post-failure guard and storage recovery; never a frozen automatic success',
        independent_count_fits_new=2,independent_count_references_reused=2,
        root_cause='Not established; no claim that storage caused the prior incomplete read',
        prior_failure_report=str(old/'report.json'),existing_comparators_unchanged=True)
    write_json(out/'protocol.json',protocol)
    report=dict(status='waiting_for_existing_queues_and_multivi_diagnostics',runs=[],
                protocol_sha256=sha256(out/'protocol.json'),formal_heldout=False,automatic_generation=False,
                source_code_changed_in_active_trials=False,source_native_algorithm_modified=False,
                planned_count_runs=8,planned_differential_runs=8,original_count_references_reused=[])
    def save():write_json(out/'report.json',report)
    def step(name,operation):
        row=dict(stage=name,status='running');report['runs'].append(row);save();tick=time.monotonic()
        try:
            idle()
            for path,expected in frozen.items():require(sha256(path)==expected,'E_FROZEN','Recovery input/code changed')
            row.update(operation() or {});row['status']='passed'
        except Exception as exc:
            row.update(status='failed',code=getattr(exc,'code','E_RECOVERY'),error=str(exc));raise
        finally:row['elapsed_seconds']=time.monotonic()-tick;save();print(name,row['status'],flush=True)
        return row
    save();start=time.monotonic()
    try:
        gate=SSD/'followup-stages-02/report.json'
        while not gate.is_file() or read_json(gate).get('status') not in ('finished_inspect_individual_results','blocked_remaining_stages_not_run'):
            require(time.monotonic()-start<5*86400,'E_UPSTREAM_TIMEOUT','Bounded five-day prerequisite wait expired');time.sleep(10)
        require(shutil.disk_usage(ROOT).free>20*1024**3 and shutil.disk_usage('D:/').free>20*1024**3,'E_HOST_STORAGE','Recovery needs disk headroom')
        report['gate_sha256']=sha256(gate)
        report['prior_guard_failure_sha256']=sha256(SSD/'bulk-atac-complete-recovery-02/report.json')
        previous=read_json(SSD/'bulk-atac-chain-build-03/report.json');parent=previous['image_id']
        tools=copy.deepcopy(read_json(SSD/'bulk-atac-chain-build-03/tools.json')['tools'])
        counter=next(t for t in tools if t['tool_id']=='featurecounts-atac-paired')
        counter.update(adapter='complete_featurecounts_adapter:run',adapter_version='0.2.1-complete-input',
                       adapter_auxiliary_files=['featurecounts_adapter.py'])
        ctx=out/'context';ctx.mkdir();shutil.copyfile(guard,ctx/guard.name)
        write_json(ctx/'registry.json',{'tools':tools});write_json(out/'tools.json',{'tools':tools})
        alias='biopack/complete-count-parent:20261126';tag='biopack/formal-bulk-atac-complete:20261126-a03'
        (ctx/'Dockerfile').write_text('FROM '+alias+'\nCOPY complete_featurecounts_adapter.py /opt/biopack/complete_featurecounts_adapter.py\nCOPY registry.json /opt/biopack/tools/registry.json\n')
        def build():
            p=process.run(['docker','tag',parent,alias],capture_output=True,text=True,timeout=30);require(p.returncode==0,'E_IMAGE',p.stderr)
            p=process.run(['docker','image','inspect',alias,'--format','{{.Id}}'],capture_output=True,text=True,timeout=30)
            require(p.returncode==0 and p.stdout.strip()==parent,'E_IMAGE','Build parent alias differs')
            with (out/'build.log').open('w',encoding='utf8') as log:
                p=process.run(['docker','build','--network','none','--progress','plain','-t',tag,str(ctx)],stdout=log,stderr=process.STDOUT,timeout=1800)
            require(p.returncode==0,'E_BUILD','Complete-input wrapper image failed')
            p=process.run(['docker','image','inspect',tag,'--format','{{.Id}}'],capture_output=True,text=True,timeout=30)
            require(p.returncode==0 and p.stdout.strip().startswith('sha256:'),'E_IMAGE','Image identity unavailable')
            return dict(image_id=p.stdout.strip(),parent_image_id=parent,adapter_sha256=sha256(guard))
        with process.runtime_session():
            built=step('build_complete_input_guard',build);image=built['image_id'];report['image_id']=image
            images=STUDY/'bulk-atac-complete-images-04';images.mkdir(exist_ok=False)
            builder=read_json(STUDY/'bounded-sif-calibration-01/report.json')['builder_image_id']
            def convert():
                assets=convert_sif(image,images,dict(sif_builder_image=builder,sif_tmpfs_mb=4096,build_timeout_seconds=1800))
                require(assets['sif']['status']=='passed','E_BUILD','Native SIF conversion failed')
                return dict(artifacts=assets,folder=str(images))
            converted=step('oci_and_native_sif',convert)
            sif=out/'image.sif';shutil.copyfile(images/'image.sif',sif)
            require(sha256(sif)==converted['artifacts']['sif']['sha256'],'E_CHECKSUM','Active SIF copy mismatch')
            union=old/'union'
            expected_union=read_json(old/'report.json')['union']
            for name,value in expected_union['files'].items():require(sha256(union/name)==value,'E_FROZEN','Original union changed')
            report['union_reused']=dict(source=str(union),receipt=expected_union)
            requests=out/'count-requests';requests.mkdir()
            jobroot=ROOT/'.runtime/bulk-atac-complete-recovery-jobs-03';os.environ['BIOPACK_JOB_ROOT']=str(jobroot)
            cache=ROOT/'.runtime/bulk-atac-native-complete-03';cache.mkdir(exist_ok=False)
            design=read_json(SSD/'bulk-atac-biological-design-01/design.json')
            for path,value in design['source_files'].items():require(sha256(path)==value,'E_FROZEN','Source culture metadata changed')
            by_id={s['file_id']:s for s in design['samples']};assembly=[]
            for sample in original['samples']:
                existing=old/'count-requests'/(sample+'.json')
                if existing.is_file():request=existing;req=read_json(request)
                else:
                    req=read_json(STUDY/'bulk-atac-requests-02'/(sample+'.json'))
                    req['contract_id']='region_quantification/bulk_paired_fragment_overlaps@1.0.0';req['parameters']={}
                    req['execution'].update(cpus=2,memory_mb=4096,timeout_seconds=7200)
                    req['inputs']['regions']=dict(path=(union/'regions.bed').as_posix(),sha256=expected_union['files']['regions.bed'],format='bed',
                        semantic_type='genomic_intervals',assembly='GRCh38',species=req['inputs']['alignment']['species'],
                        region_set_version=expected_union['region_set_version'],source='Four complete MACS3 native peak sets; source_mapping.tsv',
                        source_version=sha256(old/'union-inputs.json'),coordinates='0-based-half-open',chromosome_style='chr')
                    for d in req['inputs'].values():d['path']=Path(d['path']).as_posix()
                    request=requests/(sample+'.json');write_json(request,req)
                request_hash=sha256(request);validate_inputs(req,request.parent)
                nout=old/'counts'/sample/'original'
                if (nout/'receipt.json').is_file():
                    receipt=read_json(nout/'receipt.json')
                    require(receipt['request_sha256']==request_hash and sha256(nout/'reference.tsv')==receipt['counts_sha256'],'E_FROZEN','Native reference mismatch')
                    report['original_count_references_reused'].append(dict(sample=sample,path=str(nout),receipt_sha256=sha256(nout/'receipt.json')));save()
                else:
                    nout=out/'counts'/sample/'original';nout.mkdir(parents=True)
                    bam=cache/(sample+'.bam');staging=stage(Path(req['inputs']['alignment']['path']),bam,req['inputs']['alignment']['sha256'])
                    write_json(nout/'staging.json',staging)
                    step('native_count_'+sample,lambda request=request,bam=bam,nout=nout:native(previous['parent_image_id'],
                        [(code,'/code',True),(request,'/request.json',True),(bam,'/input.bam',True),(union/'regions.bed','/regions.bed',True),(nout,'/outputs',False)],
                        ['/code/featurecounts_original_full.py','/request.json','/input.bam','/regions.bed','/outputs'],nout,4096,2,7200))
                for backend in ('docker','singularity'):
                    dest=out/'counts'/sample/backend
                    def count(request=request,dest=dest,backend=backend,nout=nout,request_hash=request_hash):
                        require(sha256(request)==request_hash,'E_FROZEN','Common count request changed')
                        require(shutil.disk_usage(ROOT).free>15*1024**3,'E_HOST_STORAGE','Internal input staging reserve too low')
                        result=run_with_receipt(run,jobroot,counter['tool_id'],request,dest,backend,image=image if backend=='docker' else str(sif),
                                               tool_record=counter,runtime_helper=HELPER if backend=='singularity' else None)
                        require(result['status']=='passed','E_EXECUTION',str(result.get('errors',[])))
                        require(read_json(dest/'complete-input-check.json')['status']=='passed','E_INCOMPLETE_READ','Complete input audit missing')
                        return dict(comparison=compare(dest,nout),output=str(dest),request_sha256=request_hash,result_sha256=sha256(dest/'result.json'))
                    step('count_'+sample+'_'+backend,count)
                data=out/'counts'/sample/'docker/core.h5ad'
                assembly.append(dict(container_path='/counts/'+sample+'.h5ad',sha256=sha256(data),host_path=str(data),metadata=by_id[sample]))
            write_json(out/'assembly.json',dict(samples=assembly));matrices=out/'matrices';matrices.mkdir()
            mounts=[(code,'/code',True),(out/'assembly.json','/manifest.json',True),(matrices,'/outputs',False)]
            mounts.extend((Path(r['host_path']),r['container_path'],True) for r in assembly)
            step('assemble_complete_views',lambda:native(image,mounts,['/code/atac_full_matrix_assemble.py','/manifest.json','/outputs'],matrices,4096,2,600))
            for view in original['views']:
                inp=matrices/view;request=inp/'request.json';frozen_request=sha256(request);validate_inputs(read_json(request),inp)
                for method in ('pydeseq2','edger'):
                    tool=next(t for t in tools if t['tool_id']==method+'-atac-biological')
                    for backend in ('docker','singularity'):
                        dest=out/'differential'/view/method/backend
                        def differential(request=request,dest=dest,backend=backend,tool=tool):
                            require(sha256(request)==frozen_request,'E_FROZEN','Common differential request changed')
                            result=run_with_receipt(run,jobroot,tool['tool_id'],request,dest,backend,image=image if backend=='docker' else str(sif),
                                                   tool_record=tool,runtime_helper=HELPER if backend=='singularity' else None)
                            require(result['status']=='passed','E_EXECUTION',str(result.get('errors',[])))
                            return dict(output=str(dest),request_sha256=frozen_request,result_sha256=sha256(dest/'result.json'))
                        step(view+'_'+method+'_'+backend,differential)
                    actual=out/'differential'/view/method/'docker/core.tsv';ref=actual.parent.parent/'original';ref.mkdir()
                    step(view+'_'+method+'_native',lambda inp=inp,actual=actual,ref=ref,method=method:native(image,
                        [(code,'/reference',True),(inp,'/inputs',True),(actual,'/actual.tsv',True),(ref,'/outputs',False)],
                        ['/reference/bulk_design_original.py','--method',method,'--request','/inputs/request.json','--actual','/actual.tsv','--output','/outputs'],ref,8192,2,7200))
                    import numpy as np
                    import pandas as pd
                    a=pd.read_csv(actual,sep='\t');b=pd.read_csv(actual.parent.parent/'singularity/core.tsv',sep='\t')
                    require(list(a.feature_id)==list(b.feature_id),'E_OUTPUT','SIF identities differ')
                    for col in ('effect','statistic','pvalue','padj'):np.testing.assert_allclose(a[col],b[col],rtol=1e-6,atol=1e-8,equal_nan=True)
                    require(list(a.test_status)==list(b.test_status),'E_OUTPUT','SIF status differs')
                    write_json(ref/'sif-comparison.json',dict(status='passed',rtol=1e-6,atol=1e-8,
                        reference_comparison_sha256=sha256(ref/'comparison.json'),docker_output_sha256=sha256(actual),
                        sif_output_sha256=sha256(actual.parent.parent/'singularity/core.tsv')))
        report['status']='passed'
    except Exception as exc:report.update(status='incomplete',code=getattr(exc,'code','E_RECOVERY'),error=str(exc))
    report.update(ended_utc=datetime.now(timezone.utc).isoformat(),elapsed_seconds_including_wait=time.monotonic()-start);save();print(report['status'],flush=True)


if __name__=='__main__':main()
