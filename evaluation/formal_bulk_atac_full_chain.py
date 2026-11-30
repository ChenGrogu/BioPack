"""Bounded serial four-complete-BAM analysis after native recovery.

Developer-authored adapters, not held-out automated packaging. The full and
autosomal views, model settings and comparisons freeze before this run starts.
"""
from pathlib import Path
import hashlib
import os
import shutil
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.execution import run
from biopack.validation import validate_inputs
from evaluation import native_container
from evaluation.experiment_storage import run_with_receipt
from evaluation.featurecounts_compare import compare
from evaluation.formal_serial_recovery_v3 import idle

SSD = ROOT/'artifacts/formal-recovery-20261126'
STUDY = Path('D:/BioPack/formal-study-20261125')
HELPER = 'sha256:b6cfd29a50841ab4d0cf93cf1e1aede560a07262ebdb1ae0c333e25aaa967ae1'


def native(image, mounts, args, destination, memory=2048, cpus=1, timeout=3600):
    work=STUDY/'bulk-atac-chain-native-work-01'/hashlib.sha256(str(destination).encode()).hexdigest()[:20]
    work.mkdir(parents=True,exist_ok=False)
    mounts=[*mounts,(work,'/work',False)]
    command = ['docker', 'run', '--rm', '--network', 'none', '--read-only', '--user', '65532:65532',
               '--cpus', str(cpus), '--memory', str(memory)+'m', '--cap-drop', 'ALL',
               '--security-opt', 'no-new-privileges', '--tmpfs', '/tmp:rw,size=256m',
               '--workdir', '/work', '-e', 'HOME=/work', '-e', 'TMPDIR=/work', '-e', 'OPENBLAS_NUM_THREADS='+str(cpus),
               '-e', 'OMP_NUM_THREADS='+str(cpus)]
    for source, target, readonly in mounts:
        command += ['--mount', f'type=bind,source={source},target={target}' + (',readonly' if readonly else '')]
    command += ['--entrypoint', 'python', image, *args]
    row = dict(status='running', image_id=image)
    with (destination/'native-runtime.log').open('w', encoding='utf8') as log:
        completed = native_container.run(command, log, timeout, row)
    require(completed.returncode == 0, 'E_REFERENCE', 'Full native step failed; inspect '+str(destination/'native-runtime.log'))
    return row


def main():
    out = SSD/'bulk-atac-full-chain-01'; out.mkdir(exist_ok=False)
    code = out/'code'; code.mkdir()
    for name in ('atac_peak_union_original.py', 'featurecounts_original_full.py', 'featurecounts_compare.py',
                 'atac_full_matrix_assemble.py', 'bulk_design_original.py', 'bulk_design_original.R'):
        shutil.copyfile(ROOT/'evaluation'/name, code/name)
    protocol = dict(driver_sha256=sha256(__file__), code={str(p):sha256(p) for p in code.iterdir()},
                    views=['all_nuclear', 'all_autosomes'], samples=['ENCFF128WZG','ENCFF534DCE','ENCFF415FEC','ENCFF646NWY'],
                    contrast='K562 minus GM12878', filtering='No count/condition-effect filter; full selected region sets',
                    expected_count_runs=8, expected_independent_count_runs=4,
                    expected_differential_runs=8, expected_independent_differential_runs=4,
                    count_tolerance='exact', differential_rtol=1e-6, differential_atol=1e-8,
                    cohorts=1, inferential_scope='Measured independent cultures; two cell lines, not independent human subjects',
                    limitations=['Cell line is confounded with source experiment; no population-level or empirical FDR claim',
                                 'Region discovery uses these four samples; biological results are illustrative, not ground truth',
                                 'Two region views share the same four cultures and are not independent cohorts'],
                    automatic_generation=False, preparation_inputs='Complete previously selected primary nuclear BAMs')
    write_json(out/'protocol.json', protocol)
    record = dict(status='waiting_for_serial_recovery', runs=[], protocol_sha256=sha256(out/'protocol.json'), human_control='not_run')
    write_json(out/'report.json', record); start = time.monotonic()
    def save(): write_json(out/'report.json', record)
    def step(name, operation):
        row = dict(stage=name, status='running'); record['runs'].append(row); save(); tick=time.monotonic()
        try:
            idle()
            for p,h in protocol['code'].items(): require(sha256(p)==h,'E_FROZEN','Independent code changed')
            row.update(operation() or {}); row['status']='passed'
        except Exception as exc:
            row.update(status='failed', code=getattr(exc,'code','E_STAGE'), error=str(exc)); raise
        finally: row['elapsed_seconds']=time.monotonic()-tick; save(); print(name,row['status'],flush=True)
        return row
    try:
        gate=SSD/'serial-recovery-batch-03/report.json'
        while not gate.exists() or read_json(gate)['status'] not in ('finished_check_individual_stage_results','blocked_remaining_stages_not_run'):
            require(time.monotonic()-start<86400,'E_UPSTREAM_TIMEOUT','Bounded24h wait expired');time.sleep(10)
        for path in [SSD/'macs3-heldout-original-references-03/report.json', SSD/'macs3-k562-original-references-05/report.json',
                     SSD/'bulk-atac-count-analysis-03/report.json']:
            require(path.exists() and read_json(path)['status']=='passed','E_PREREQUISITE','Native complete peaks and corrected common count adapter must pass: '+str(path))
        build=read_json(SSD/'bulk-atac-chain-build-03/report.json'); tools=read_json(SSD/'bulk-atac-chain-build-03/tools.json')['tools']
        image=build['image_id'];sif=STUDY/'bulk-atac-chain-images-02/image.sif'
        require(sif.is_file(),'E_IMAGE','Corrected descriptor SIF missing')
        record.update(status='running', image_id=image, sif_sha256=sha256(sif), upstream_report_sha256=sha256(gate));save()
        design=read_json(SSD/'bulk-atac-biological-design-01/design.json')
        for p,h in design['source_files'].items():require(sha256(p)==h,'E_FROZEN','Producer biological metadata changed')
        design_by_id={s['file_id']:s for s in design['samples']}
        peaks=out/'peaks';peaks.mkdir();union=out/'union';union.mkdir();sources=[]
        for folder in ('macs3-heldout-original-references-03','macs3-k562-original-references-05'):
            for r in read_json(SSD/folder/'report.json')['runs']:
                p=Path(r['output'])/'native_peaks.narrowPeak';h=r['receipt']['native_peaks_sha256']
                require(sha256(p)==h,'E_CHECKSUM','Native peak set changed');q=peaks/(r['file_id']+'.narrowPeak');shutil.copyfile(p,q)
                sources.append(dict(sample_id=r['file_id'],container_path='/peaks/'+q.name,sha256=h,source=str(p)))
        write_json(out/'union-inputs.json',dict(assembly='GRCh38',sources=sources))
        jobroot=STUDY/'bulk-atac-full-chain-jobs-01';os.environ['BIOPACK_JOB_ROOT']=str(jobroot)
        with process.runtime_session():
            step('full_four_sample_peak_union',lambda: native(build['parent_image_id'],[(code,'/code',True),(peaks,'/peaks',True),
                 (out/'union-inputs.json','/manifest.json',True),(union,'/outputs',False)],
                 ['/code/atac_peak_union_original.py','/manifest.json','/outputs'],union,512,1,300))
            u=read_json(union/'receipt.json');record['union']=u;save();requests=out/'count-requests';requests.mkdir();assembly=[]
            counter=next(t for t in tools if t['tool_id']=='featurecounts-atac-paired')
            for sample in protocol['samples']:
                initial=(STUDY/'bulk-atac-requests-02'/(sample+'.json'))
                if not initial.exists():
                    sel=read_json(STUDY/'macs3-k562-reference-selection-02/report.json')
                    initial=Path(next(r['request'] for r in sel['runs'] if r['file_id']==sample))
                req=read_json(initial);req['contract_id']='region_quantification/bulk_paired_fragment_overlaps@1.0.0'
                req['parameters']={};req['execution'].update(cpus=2,memory_mb=4096,timeout_seconds=7200)
                req['inputs']['regions']=dict(path=(union/'regions.bed').as_posix(),sha256=u['files']['regions.bed'],format='bed',
                    semantic_type='genomic_intervals',assembly='GRCh38',species=req['inputs']['alignment']['species'],
                    region_set_version=u['region_set_version'],source='Four complete MACS3 native peak sets; source_mapping.tsv',
                    source_version=sha256(out/'union-inputs.json'),coordinates='0-based-half-open',chromosome_style='chr')
                for d in req['inputs'].values():d['path']=Path(d['path']).as_posix()
                p=requests/(sample+'.json');write_json(p,req);validate_inputs(req,p.parent)
                nout=out/'counts'/sample/'original';nout.mkdir(parents=True)
                step('original_count_'+sample,lambda p=p,req=req,nout=nout: native(build['parent_image_id'],
                    [(code,'/code',True),(p,'/request.json',True),(Path(req['inputs']['alignment']['path']),'/input.bam',True),
                     (union/'regions.bed','/regions.bed',True),(nout,'/outputs',False)],
                    ['/code/featurecounts_original_full.py','/request.json','/input.bam','/regions.bed','/outputs'],nout,4096,2,7200))
                for backend in ('docker','singularity'):
                    dest=out/'counts'/sample/backend
                    def count(p=p,dest=dest,backend=backend,nout=nout):
                        result=run_with_receipt(run,jobroot,counter['tool_id'],p,dest,backend,image=image if backend=='docker' else str(sif),
                             tool_record=counter,runtime_helper=HELPER if backend=='singularity' else None)
                        require(result['status']=='passed','E_EXECUTION',str(result.get('errors',[])))
                        return dict(comparison=compare(dest,nout),output=str(dest),request_sha256=sha256(p),result_sha256=sha256(dest/'result.json'))
                    step('count_'+sample+'_'+backend,count)
                result=read_json(out/'counts'/sample/'docker/result.json')
                descriptor=result['outputs']['core'];data=out/'counts'/sample/'docker'/descriptor['path']
                assembly.append(dict(container_path='/counts/'+sample+'.h5ad',sha256=sha256(data),host_path=str(data),metadata=design_by_id[sample]))
            write_json(out/'assembly.json',dict(samples=assembly));matrices=out/'matrices';matrices.mkdir()
            mounts=[(code,'/code',True),(out/'assembly.json','/manifest.json',True),(matrices,'/outputs',False)]
            mounts.extend((Path(r['host_path']),r['container_path'],True) for r in assembly)
            step('assemble_complete_count_views',lambda: native(image,mounts,['/code/atac_full_matrix_assemble.py','/manifest.json','/outputs'],matrices,4096,2,600))
            for view in protocol['views']:
                inp=matrices/view;p=inp/'request.json';validate_inputs(read_json(p),p.parent);frozen_request=sha256(p)
                for method in ('pydeseq2','edger'):
                    tool=next(t for t in tools if t['tool_id']==method+'-atac-biological')
                    for backend in ('docker','singularity'):
                        dest=out/'differential'/view/method/backend
                        def differential(p=p,dest=dest,backend=backend,tool=tool):
                            require(sha256(p)==frozen_request,'E_FROZEN','Common differential request changed')
                            result=run_with_receipt(run,jobroot,tool['tool_id'],p,dest,backend,image=image if backend=='docker' else str(sif),tool_record=tool,
                                                  runtime_helper=HELPER if backend=='singularity' else None)
                            require(result['status']=='passed','E_EXECUTION',str(result.get('errors',[])))
                            return dict(output=str(dest),request_sha256=frozen_request,result_sha256=sha256(dest/'result.json'))
                        step(view+'_'+method+'_'+backend,differential)
                    actual=out/'differential'/view/method/'docker/core.tsv';nout=out/'differential'/view/method/'original';nout.mkdir()
                    step(view+'_'+method+'_independent_original',lambda inp=inp,actual=actual,nout=nout,method=method: native(image,
                        [(code,'/reference',True),(inp,'/inputs',True),(actual,'/actual.tsv',True),(nout,'/outputs',False)],
                        ['/reference/bulk_design_original.py','--method',method,'--request','/inputs/request.json','--actual','/actual.tsv','--output','/outputs'],nout,8192,2,7200))
                    # The same original expected values are reused to check SIF; no repeat original fit.
                    import numpy as np
                    import pandas as pd
                    a=pd.read_csv(actual,sep='\t');b=pd.read_csv(actual.parent.parent/'singularity/core.tsv',sep='\t')
                    require(list(a.feature_id)==list(b.feature_id),'E_OUTPUT','SIF region identities/order changed')
                    for col in ('effect','statistic','pvalue','padj'):np.testing.assert_allclose(a[col],b[col],rtol=1e-6,atol=1e-8,equal_nan=True)
                    require(list(a.test_status)==list(b.test_status),'E_OUTPUT','SIF tested/missing statuses changed')
                    write_json(nout/'sif-comparison.json',dict(status='passed',rtol=1e-6,atol=1e-8,reference_comparison_sha256=sha256(nout/'comparison.json'),
                               docker_output_sha256=sha256(actual),sif_output_sha256=sha256(actual.parent.parent/'singularity/core.tsv')))
        record['status']='passed'
    except Exception as exc:record.update(status='incomplete',code=getattr(exc,'code','E_CHAIN'),error=str(exc))
    record['elapsed_seconds_including_wait']=time.monotonic()-start;save();print(record['status'],flush=True)


if __name__=='__main__':main()
