"""One bounded real-data native qualification under the prospectively frozen design."""
from pathlib import Path
from datetime import datetime,timezone
import sys,os,time,uuid
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc10'
sys.path.insert(0,str(CORE));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import read_json,write_json,require,sha256
from biopack.study import verify_files


def main():
    protocol=ROOT/'artifacts/gpb-capability-execution-20261130/recent-bulk-protocol-02';lock=read_json(protocol/'lock.json');verify_files({row['path']:row['sha256'] for row in lock['files']})
    out=ROOT/'artifacts/gpb-capability-execution-20261130/recent-bulk-native-01';out.mkdir(exist_ok=False)
    output=out/'output';output.mkdir();label='recent-paper-native-'+uuid.uuid4().hex
    request=read_json(protocol/'request.json')
    args=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cpus','1','--memory','4g','--memory-swap','4g','--cap-drop','ALL','--security-opt','no-new-privileges','--tmpfs','/tmp:rw,size=512m','--label','biopack.experiment='+label,'-e','OMP_NUM_THREADS=1','-e','OPENBLAS_NUM_THREADS=1','-e','MKL_NUM_THREADS=1','-e','HOME=/tmp']
    for source,target in [(protocol/'request.json','/request.json'),(request['inputs']['matrix']['path'],'/input.h5ad'),(ROOT/'evaluation/gpb_recent_paper_reference.py','/reference.py'),(ROOT/'evaluation/gpb_recent_paper_reference.R','/reference.R')]:
        args+=['--mount',f'type=bind,source={source},target={target},readonly']
    args+=['--mount',f'type=bind,source={output},target=/output','--entrypoint','python',lock['image_id'],'/reference.py','--request','/request.json','--input','/input.h5ad','--output','/output']
    report=dict(status='running',protocol_sha256=sha256(protocol/'lock.json'),driver_sha256=sha256(__file__),started_utc=datetime.now(timezone.utc).isoformat(),command=args,
                scope='Independent original edgeR full-count-table analysis under reconstructed fixed-line design; no standard adapter/SIF or whole-paper reproduction claim',concurrency=lock['resource_concurrency'])
    write_json(out/'report.json',report);start=time.monotonic()
    with process.runtime_session():
        try:
            with (out/'native.log').open('wb') as log:r=process.run(args,stdout=log,stderr=process.STDOUT,timeout=1860)
            report['returncode']=r.returncode;require(r.returncode==0,'E_REFERENCE','Original edgeR call failed')
            native=read_json(output/'native_receipt.json');require(native['status']=='completed_original_call','E_REFERENCE','Missing completed fit receipt')
            import pandas as pd,numpy as np
            table=pd.read_csv(output/'native_differential.tsv',sep='\t');tested=table.tested
            require(len(table)==19417 and len(set(table.feature_id))==19417,'E_OUTPUT','Lost complete feature axis')
            require(tested.any() and np.isfinite(table.loc[tested,['logFC','logCPM','LR','PValue','FDR']]).all().all(),'E_OUTPUT','Nonfinite tested statistics')
            require(table.loc[~tested,['logFC','logCPM','LR','PValue','FDR']].isna().all().all(),'E_OUTPUT','Filtered statistics must be null')
            require(table.loc[tested,'PValue'].between(0,1).all() and table.loc[tested,'FDR'].between(0,1).all(),'E_OUTPUT','Invalid probability')
            verify_files({row['path']:row['sha256'] for row in lock['files']});report.update(status='passed_native_qualification',native=native,outputs=[dict(path=p.name,sha256=sha256(p),size_bytes=p.stat().st_size) for p in sorted(output.iterdir()) if p.is_file()])
        except Exception as exc:report.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
        finally:
            ids=process.check_output(['docker','ps','-q','--filter','label=biopack.experiment='+label],text=True,stderr=process.DEVNULL,timeout=30).split()
            for cid in ids:process.run(['docker','rm','-f',cid],capture_output=True,timeout=30)
            report.update(elapsed_seconds=time.monotonic()-start,ended_utc=datetime.now(timezone.utc).isoformat(),owned_containers_cleaned=ids);write_json(out/'report.json',report)
    print(report['status'],report.get('error',''),flush=True)


if __name__=='__main__':main()
