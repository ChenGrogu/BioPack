"""Before onboarding, execute two full native CGS references with fixed limits."""
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
import native_container


def main(attempt=1, memory_mb=8192):
    study=Path('D:/BioPack/formal-study-20261125');out=study/f'pycistopic-original-references-{attempt:02d}';out.mkdir(exist_ok=False)
    code=out/'code';code.mkdir()
    for name in ['pycistopic_original.py','pycistopic_compare.py']:shutil.copyfile(ROOT/'evaluation'/name,code/name)
    build=read_json(study/'pycistopic-reference-environment-02/receipt.json');require(build['status']=='passed','E_UPSTREAM','Native environment missing')
    requests=[study/'multiome-data-02'/name/'atac_request.json' for name in ('10k_PBMC_Multiome_nextgem_Chromium_X','pbmc_granulocyte_sorted_10k')]
    write_json(out/'protocol.json',dict(image_id=build['image_id'],reference_files={str(p):sha256(p) for p in code.iterdir()},
        request_files={str(p):sha256(p) for p in requests},source_commit=build['source_commit'],
        limits=dict(cpus=2,memory_mb=memory_mb,timeout_seconds=3600,shared_memory_mb=1536),
        rtol=1e-6,atol=1e-8,model_cpu=1,iterations=150,default_hyperparameters=True,adapter_authored=False,
        all_cells_and_binary_regions=True,evaluator_only=True,formal_onboarding='not_started',
        transport_note='Native Ray sockets use Linux tmpfs /tmp/ray; attempt01 Windows-mounted /work cannot support Unix sockets. Attempt02 full native workers exceeded8GiB; subsequent12288MiB aligns with original public request. Memory guards unchanged; same method source, inputs, iterations, tolerances.',
        driver_sha256=sha256(__file__),transport_helper_sha256=sha256(native_container.__file__),
        timeout_cleanup='Unique per-run container name and ownership label; stop only this container on evaluator timeout. Earlier natural failures retained.'))
    rows=[]
    with process.runtime_session():
        for request in requests:
            dest=out/request.parent.name;dest.mkdir();work=dest/'work';work.mkdir();start=time.monotonic()
            row=dict(dataset=request.parent.name,output=str(dest),status='not_run')
            cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges',
                 '--cpus','2','--memory',f'{memory_mb}m','--shm-size','1536m','--tmpfs','/tmp:rw,size=128m','--workdir','/work',
                 '-e','HOME=/work','-e','TMPDIR=/work','-e','OPENBLAS_NUM_THREADS=1','-e','OMP_NUM_THREADS=1']
            for src,target,ro in [(request.parent,'/inputs',True),(code,'/reference',True),(dest,'/outputs',False),(work,'/work',False)]:
                cmd+=['--mount',f'type=bind,source={src},target={target}'+(',readonly' if ro else '')]
            cmd+=['--entrypoint','/opt/reference-env/bin/python',build['image_id'],'-I','/reference/pycistopic_original.py','/inputs/atac_request.json','/outputs'];row['command']=cmd
            try:
                with (dest/'runtime.log').open('w',encoding='utf8') as log:r=native_container.run(cmd,log,3600,row)
                row['returncode']=r.returncode;require(r.returncode==0,'E_REFERENCE','Native full CGS failed')
                receipt=read_json(dest/'receipt.json');require(receipt['status']=='passed','E_REFERENCE','Incomplete native result')
                row.update(status='passed',receipt=receipt,reference_sha256=sha256(dest/'reference.tsv'))
            except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
            row['elapsed_seconds']=time.monotonic()-start;rows.append(row);write_json(out/'report.json',dict(status='running',runs=rows));print(row['dataset'],row['status'],flush=True)
    write_json(out/'report.json',dict(status='passed' if all(r['status']=='passed' for r in rows) else 'incomplete',runs=rows,adapter_authored=False))


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--attempt',type=int,default=1);p.add_argument('--memory-mb',type=int,default=8192);a=p.parse_args();main(a.attempt,a.memory_mb)
