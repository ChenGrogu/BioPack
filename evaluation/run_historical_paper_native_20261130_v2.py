"""Run the complete original Baron notebook computation on all deposited cells."""
from pathlib import Path
from datetime import datetime,timezone
import sys,os,time,uuid
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc11'
sys.path.insert(0,str(CORE));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import read_json,write_json,require,sha256
from biopack.study import verify_files


def main():
    case=ROOT/'artifacts/gpb-capability-execution-20261130/historical-protocol-03';lock=read_json(case/'lock.json');verify_files(lock['files'])
    out=ROOT/'artifacts/gpb-capability-execution-20261130/historical-native-02';out.mkdir(exist_ok=False);output=out/'output';output.mkdir()
    label='historical-paper-'+uuid.uuid4().hex;request=read_json(case/'request.json')
    args=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cpus','2','--memory','8g','--memory-swap','8g','--cap-drop','ALL','--security-opt','no-new-privileges','--tmpfs','/tmp:rw,size=1024m','--label','biopack.experiment='+label]
    for key,value in {'HOME':'/tmp','OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1','NUMBA_NUM_THREADS':'1','MPLCONFIGDIR':'/tmp/matplotlib','NUMBA_CACHE_DIR':'/tmp/numba'}.items():args+=['-e',key+'='+value]
    for source,target in [(ROOT/'evaluation/gpb_historical_paper_reference.py','/reference.py'),(request['inputs']['matrix']['path'],'/input.h5ad')]:args+=['--mount',f'type=bind,source={source},target={target},readonly']
    args+=['--mount',f'type=bind,source={output},target=/output','--entrypoint','/opt/paper2020/bin/python',lock['image_id'],'-I','/reference.py','--input','/input.h5ad','--output','/output']
    report=dict(status='running',started_utc=datetime.now(timezone.utc).isoformat(),driver_sha256=sha256(__file__),protocol_sha256=sha256(case/'lock.json'),command=args,
                scope='Independent original notebook workflow on full deposited representation; API repair disclosed. No standard adapter or exact author-output claim.',concurrency=lock['concurrency'])
    write_json(out/'report.json',report);start=time.monotonic()
    with process.runtime_session():
        try:
            with (out/'native.log').open('wb') as log:r=process.run(args,stdout=log,stderr=process.STDOUT,timeout=3660)
            report['returncode']=r.returncode;require(r.returncode==0,'E_REFERENCE','Historical original call failed')
            native=read_json(output/'native_receipt.json');require(native['status']=='completed_original_call','E_REFERENCE','Missing native completion')
            import numpy as np,pandas as pd
            from scipy import sparse
            obs=pd.read_csv(output/'native_cells.tsv',sep='\t',index_col=0);features=pd.read_csv(output/'native_features.tsv',sep='\t',index_col=0)
            require(obs.index.is_unique and features.index.is_unique and 0<len(obs)<=8569 and 0<len(features)<=20125,'E_OUTPUT','Invalid retained identities')
            for name in ('X_pca','X_pca_hm','X_umap_hm'):
                x=np.load(output/(name+'.npy'));require(x.shape[0]==len(obs) and np.isfinite(x).all(),'E_OUTPUT','Bad embedding')
            for name in ('connectivities','distances'):
                x=sparse.load_npz(output/(name+'.npz'));require(x.shape==(len(obs),len(obs)) and np.isfinite(x.data).all() and (x.data>=0).all(),'E_OUTPUT','Bad graph')
            require(all('leiden_hm_r'+k in obs for k in ['0_1','0_3','0_5','0_7','0_9']),'E_OUTPUT','Missing native cluster resolutions')
            verify_files(lock['files']);report.update(status='passed_native_qualification',native=native,outputs=[dict(path=p.name,sha256=sha256(p),size_bytes=p.stat().st_size) for p in sorted(output.iterdir()) if p.is_file()])
        except Exception as exc:report.update(status='failed',code=getattr(exc,'code','E_REFERENCE'),error=str(exc))
        finally:
            ids=process.check_output(['docker','ps','-q','--filter','label=biopack.experiment='+label],text=True,stderr=process.DEVNULL,timeout=45).split()
            for cid in ids:process.run(['docker','rm','-f',cid],capture_output=True,timeout=45)
            report.update(elapsed_seconds=time.monotonic()-start,ended_utc=datetime.now(timezone.utc).isoformat(),owned_containers_cleaned=ids);write_json(out/'report.json',report)
    print(report['status'],report.get('error',''),flush=True)


if __name__=='__main__':main()
