"""Freeze native MACS3 reference calls on all four full published BAMs."""
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from evaluation import native_container


def main(request_folder='bulk-atac-requests-02', output_folder='macs3-original-references-01'):
    study=Path('D:/BioPack/formal-study-20261125');build=read_json(study/'macs3-reference-environment-03/receipt.json')
    require(build['status']=='passed','E_UPSTREAM','Native environment incomplete')
    requests=read_json(study/request_folder/'report.json');require(requests['status']=='passed','E_UPSTREAM','Real full BAM requests incomplete')
    executions=[read_json(r['request'])['execution'] for r in requests['runs']]
    require(executions and all(e==executions[0] for e in executions),'E_PROTOCOL','Native batch requires identical declared execution limits')
    execution=executions[0]
    require(execution['cpus']==4 and execution['memory_mb']==12288 and 1<=execution['timeout_seconds']<=7200,
            'E_BUDGET','Expected fixed CPU/memory limits and a declared bounded native timeout')
    out=study/output_folder;out.mkdir(exist_ok=False);code=out/'code';code.mkdir()
    for name in ['macs3_original_full.py','macs3_compare.py']:shutil.copyfile(ROOT/'evaluation'/name,code/name)
    write_json(out/'protocol.json',dict(image_id=build['image_id'],source_sdist='macs3-3.0.3.tar.gz',source_sha256='ee1c892901c4010ff9e201b433c0623cbd747a3058300322386a7185623b1684',
        files={str(p):sha256(p) for p in code.iterdir()},requests={r['request']:r['request_sha256'] for r in requests['runs']},
        limits=execution,rtol=1e-6,atol=1e-12,coordinates='exact',
        driver_sha256=sha256(__file__),native_transport_sha256=sha256(native_container.__file__),
        compatibility_note='Writable per-reference /work for upstream tmp_b_c.txt and TMPDIR=/work for native pileup cache. No scientific source, request, environment version or tolerance changed. Read-only-cwd and small-tmpfs failures retained; cache-capacity explanation is a source-based inference until this full rerun succeeds.',
        model_visible_goal='Native MACS3 3.0.3 callpeak BAMPE, no control, request qvalue and effective genome size, keep-dup all because already producer-deduplicated. No shift/extension. Map narrowPeak column 7 as score_kind macs3_fold_enrichment and invert -log10 probabilities without changing their statistical meaning.',
        formal_onboarding='not_started',adapter_authored=False))
    rows=[]
    with process.runtime_session():
        for item in requests['runs']:
            p=Path(item['request']);req=read_json(p);bam=Path(req['inputs']['alignment']['path']);dest=out/item['file_id'];dest.mkdir();work=dest/'work';work.mkdir();start=time.monotonic()
            row=dict(file_id=item['file_id'],status='not_run',output=str(dest),request=str(p),request_sha256=sha256(p))
            cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges','--cpus','4','--memory','12288m','--tmpfs','/tmp:rw,size=128m','--workdir','/work','-e','HOME=/tmp','-e','TMPDIR=/work','-e','OPENBLAS_NUM_THREADS=4']
            for src,target,ro in [(p,'/request.json',True),(bam,'/input.bam',True),(code,'/reference',True),(dest,'/outputs',False),(work,'/work',False)]:cmd+=['--mount',f'type=bind,source={src},target={target}'+(',readonly' if ro else '')]
            cmd+=['--entrypoint','python',build['image_id'],'/reference/macs3_original_full.py','/request.json','/input.bam','/outputs'];row['command']=cmd
            try:
                with (dest/'runtime.log').open('w',encoding='utf8') as log:r=native_container.run(cmd,log,execution['timeout_seconds'],row)
                row['returncode']=r.returncode;require(r.returncode==0,'E_REFERENCE','Native MACS3 failed');receipt=read_json(dest/'receipt.json')
                require(receipt['status']=='passed','E_REFERENCE','Native receipt incomplete');row.update(status='passed',receipt=receipt)
            except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
            row['elapsed_seconds']=time.monotonic()-start;rows.append(row);write_json(out/'report.json',dict(status='running',runs=rows));print(item['file_id'],row['status'],flush=True)
    write_json(out/'report.json',dict(status='passed' if all(r['status']=='passed' for r in rows) else 'incomplete',runs=rows,generated_adapter='not_run'))


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--request-folder',default='bulk-atac-requests-02');p.add_argument('--output-folder',default='macs3-original-references-01')
    a=p.parse_args();main(a.request_folder,a.output_folder)
