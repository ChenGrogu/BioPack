"""One bounded source-to-delivery attempt for the selected Scanpy workflow.

Uses rc6 controller with declared source retrieval and install-site fixes; independent reference code is hidden from the model.
"""
from datetime import datetime,timezone
from pathlib import Path
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import uuid

ROOT=Path(__file__).resolve().parents[1]
CASE=ROOT/'artifacts/gpb-capability-execution-20261129/scanpy-selection-05'
CONTROLLER=ROOT/'.development/gpb-0.8.4rc6'
sys.path.insert(0,str(CONTROLLER));os.environ['BIOPACK_ROOT']=str(CONTROLLER)
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.study import verify_files


def command(argv,log,timeout):
    start=time.monotonic()
    with Path(log).open('wb') as f:r=process.run(argv,stdout=f,stderr=subprocess.STDOUT,timeout=timeout)
    return dict(returncode=r.returncode,elapsed_seconds=time.monotonic()-start,log=str(log),log_sha256=sha256(log))


def compare(output,reference,request):
    import anndata as ad
    import numpy as np
    import pandas as pd
    from scipy import sparse
    from sklearn.metrics import adjusted_rand_score
    o=Path(output);r=Path(reference);req=read_json(request);p=req['parameters']
    a=ad.read_h5ad(o/'analysis.h5ad');b=ad.read_h5ad(r/'analysis.h5ad')
    source=ad.read_h5ad(Path(request).parent/req['inputs']['matrix']['path'])
    require(list(a.obs_names)==list(b.obs_names)==list(source.obs_names),'E_FIDELITY','Cell identity/order differs')
    require(list(a.var_names)==list(b.var_names)==list(source.var_names),'E_FIDELITY','Feature identity/order differs')
    def close(x,y,exact=False):
        require(x.shape==y.shape,'E_FIDELITY','Matrix shape differs')
        if sparse.issparse(x) or sparse.issparse(y):
            x=sparse.csr_matrix(x);y=sparse.csr_matrix(y)
            require(np.isfinite(x.data).all() and np.isfinite(y.data).all(),'E_FIDELITY','Nonfinite sparse values')
            d=(x-y).tocoo()
            tolerance=0 if exact else 1e-6+1e-5*np.abs(np.asarray(y[d.row,d.col]).ravel())
            require(not d.nnz or np.all(np.abs(d.data)<=tolerance),'E_FIDELITY','Sparse numeric difference')
        else:
            require(np.array_equal(x,y) if exact else np.allclose(x,y,rtol=1e-5,atol=1e-6,equal_nan=False),'E_FIDELITY','Numeric difference')
    close(a.layers['counts'],source.layers[req['inputs']['matrix']['layer']],True)
    close(a.X,b.X);close(a.var['highly_variable'].to_numpy(),b.var['highly_variable'].to_numpy(),True)
    require(a.obsm['X_pca'].shape==(a.n_obs,p['n_pcs']) and a.obsm['X_umap'].shape==(a.n_obs,2),'E_OUTPUT','Embedding dimensions differ')
    for key in ('X_pca','X_umap'):close(a.obsm[key],b.obsm[key])
    for key in ('connectivities','distances'):close(a.obsp[key],b.obsp[key])
    x=pd.read_csv(o/'clusters.tsv',sep='\t',dtype={'object_id':str,'cluster':str})
    y=pd.read_csv(r/'clusters.tsv',sep='\t',dtype={'object_id':str,'cluster':str})
    require(x.object_id.tolist()==y.object_id.tolist(),'E_OUTPUT','Core cell order differs')
    ari=adjusted_rand_score(x.cluster,y.cluster);require(ari==1.0,'E_FIDELITY','Native cell partition differs')
    require(x.cluster.tolist()==a.obs.leiden.astype(str).tolist(),'E_OUTPUT','Core and object clusters differ')
    for key in ('total_counts','n_genes_by_counts'):close(x[key].to_numpy(),y[key].to_numpy(),True)
    x=pd.read_csv(o/'markers.tsv',sep='\t',dtype={'cluster':str,'gene':str})
    y=pd.read_csv(r/'markers.tsv',sep='\t',dtype={'cluster':str,'gene':str})
    require(list(x.columns)==list(y.columns),'E_OUTPUT','Marker schema differs')
    # Compare each native cluster's top markers; no post-outcome rank tolerance.
    for name in ('cluster','rank','gene'):require(x[name].tolist()==y[name].tolist(),'E_FIDELITY','Marker identity/ranking differs')
    for name in ('score','logfoldchanges','pvals','pvals_adj'):close(x[name].to_numpy(),y[name].to_numpy())
    return dict(status='passed',cells=a.n_obs,genes=a.n_vars,clusters=int(a.obs.leiden.nunique()),cluster_ari=ari,
        output_files={name:sha256(o/name) for name in ('clusters.tsv','analysis.h5ad','markers.tsv')},reference=str(r),tolerances=dict(rtol=1e-5,atol=1e-6))


def worker(out):
    import yaml
    lock=read_json(CASE/'lock.json');verify_files(lock['files'])
    os.environ['BIOPACK_JOB_ROOT']=str(out/'runtime-jobs')
    os.environ['BIOPACK_BUNDLE_REGISTRY']=str(out/'empty-bundles.json')
    os.environ['BIOPACK_ENVIRONMENT_REGISTRY']=str(out/'empty-environments.json')
    write_json(out/'empty-bundles.json',{'tools':[]});write_json(out/'empty-environments.json',{'images':[]})
    report=dict(status='running',family='Scanpy',version='1.11.2',lock_sha256=sha256(CASE/'lock.json'),
        started_utc=datetime.now(timezone.utc).isoformat(),runtime_scope='Docker and nonroot offline native SingularityCE helper; direct HPC not_run',
        selection='development-exposed family from fixed 17-method cohort',phases=[],runs=[],manual_adapter_edits=[],monetary_cost=None)
    save=lambda:write_json(out/'report.json',report);save();started=time.monotonic()
    try:
        prep=out/'base-preparation';prep.mkdir()
        core='sha256:c080cf59db52b4b93cedd7900d4f86452146487bb0b39d74f8f9fad871ad8064'
        process.run(['docker','tag',core,'biopack/capability-core:c080cf59'],check=True,timeout=45)
        (prep/'Dockerfile').write_text('FROM biopack/capability-core:c080cf59\nUSER 0\nENV PYTHONNOUSERSITE=1 PIP_USER=0\nRUN python -m pip --isolated install --no-user --no-cache-dir igraph==0.11.9 pynndescent==0.5.13 umap-learn==0.5.7 numba==0.61.2 llvmlite==0.44.0\nUSER 65532:65532\n',encoding='utf-8')
        phase=command(['docker','build','--progress','plain','-t','biopack/capability-scanpy-base:1.11.2-compat02',str(prep)],prep/'build.log',900)
        report['phases'].append(dict(stage='warm_base_preparation',**phase));save()
        require(phase['returncode']==0,'E_BUILD','Pinned workflow environment preparation failed')
        base=json.loads(process.check_output(['docker','image','inspect','biopack/capability-scanpy-base:1.11.2-compat02'],text=True,timeout=45))[0]
        report['base_image_id']=base['Id'];report['base_image_size_bytes']=base['Size'];save()
        from biopack.packaging import controller
        from evaluation.budget_model import ExperimentModel
        controller.Model=ExperimentModel  # Frozen evaluation budget wrapper, no core code modification.
        original_run=controller.run
        def timed_run(*args,**kwargs):
            tick=time.monotonic();row=dict(stage='docker_analysis',request=str(args[1]),output=str(args[2]),status='running')
            try:
                receipt=original_run(*args,**kwargs);row['status']=receipt['status'];return receipt
            except Exception as exc:
                row.update(status='failed',error=str(exc));raise
            finally:
                row['elapsed_seconds']=time.monotonic()-tick;report['runs'].append(row);save()
        controller.run=timed_run
        packaging_started=time.monotonic();report['source_submitted_utc']=datetime.now(timezone.utc).isoformat();save()
        result=controller.package(CASE/'sources.yaml',out/'package',config_file=CASE/'config.yaml')
        report['phases'].append(dict(stage='agent_packaging_through_docker_and_export',elapsed_seconds=time.monotonic()-packaging_started))
        report['package_status']=result.get('status');save()
        bundles=list((out/'package/methods').glob('*/bundle.json'))
        require(len(bundles)==1,'E_DELIVERY','Expected one complete mainstream workflow bundle')
        bp=bundles[0];bundle=read_json(bp);method=bp.parent
        require(bundle['validation']['docker']=='passed' and bundle['artifacts']['sif']['status']=='passed','E_DELIVERY','Docker/SIF not delivered')
        for path in lock['requests']:require(sha256(path)==lock['files'][path],'E_FROZEN','Request changed')
        from biopack.interfaces.registry import interface_scope
        from biopack.execution import run
        helper=read_json(ROOT/'artifacts/gpb-prospective-20261129/selection-01/manifest.json')['singularity_helper']
        state=read_json(out/'package/state.json');cap=state['capabilities'][bundle['tool']['tool_id']]
        attempt=next(r for r in reversed(cap['attempts']) if r.get('status')=='passed')
        with interface_scope(read_json(CASE/'interfaces.json')):
            for i,request in enumerate(lock['requests']):
                ref=out/f'original-{i}';ref.mkdir();input_dir=Path(request).parent
                argv=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL',
                    '--security-opt','no-new-privileges','--cpus','4','--memory','16g','--memory-swap','16g','--tmpfs','/tmp:rw,size=4096m',
                    '--label','biopack.console.job='+os.environ['BIOPACK_CONSOLE_JOB_ID'],
                    '--mount',f'type=bind,source={input_dir},target=/inputs,readonly',
                    '--mount',f'type=bind,source={ROOT / "evaluation/gpb_capability_scanpy_reference.py"},target=/reference.py,readonly',
                    '--mount',f'type=bind,source={ref},target=/outputs',
                    '-e','HOME=/tmp','-e','NUMBA_CACHE_DIR=/tmp/numba','-e','MPLCONFIGDIR=/tmp/matplotlib',
                    '--entrypoint','python',bundle['image_id'],'/reference.py','--request','/inputs/request.json','--output','/outputs']
                native=command(argv,out/f'original-{i}.log',1800);report['runs'].append(dict(stage='original_method',dataset=i,**native));save()
                require(native['returncode']==0,'E_REFERENCE','Native reference failed; retain generated output and original failure')
                docker=out/'package'/attempt['tests'][i]['output']
                comparison=compare(docker,ref,request);write_json(out/f'docker-{i}.comparison.json',comparison)
                report['runs'].append(dict(stage='docker_fidelity',dataset=i,**comparison));save()
                target=out/f'singularity-{i}';t=time.monotonic()
                sif=run(bundle['tool']['tool_id'],request,target,'singularity',image=str(method/'image.sif'),tool_record=bundle['tool'],asset_root=method/'assets',runtime_helper=helper)
                report['runs'].append(dict(stage='singularity_helper',dataset=i,status=sif['status'],elapsed_seconds=time.monotonic()-t,output=str(target)));save()
                require(sif['status']=='passed','E_ANALYSIS','SIF analysis failed')
                comparison=compare(target,ref,request);write_json(out/f'singularity-{i}.comparison.json',comparison)
                report['runs'].append(dict(stage='singularity_fidelity',dataset=i,**comparison));save()
        verify_files(lock['files'])
        report.update(status='passed_complete_workflow',bundle=str(bp),bundle_sha256=sha256(bp),
            source_to_validated_delivery_seconds=time.monotonic()-packaging_started)
    except Exception as exc:
        report.update(status='failed',code=getattr(exc,'code','E_EXPERIMENT'),error=str(exc))
    finally:
        report.update(ended_utc=datetime.now(timezone.utc).isoformat(),total_elapsed_seconds=time.monotonic()-started)
        usage=out/'package/model/usage.json'
        if usage.exists():report['model_usage']=dict(path=str(usage),sha256=sha256(usage))
        save()
    print(report['status'],report.get('error',''),flush=True)
    return report


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--worker',action='store_true');parser.add_argument('--output',required=True);args=parser.parse_args()
    out=Path(args.output).resolve()
    if args.worker:worker(out);return
    verify_files(read_json(CASE/'lock.json')['files'])
    require(not out.exists(),'E_OUTPUT_EXISTS','Do not overwrite an attempt');out.mkdir(parents=True)
    require(shutil.disk_usage('E:/').free>12*1024**3,'E_HOST_STORAGE','Reserve 12 GiB before attempt')
    require(not process.check_output(['docker','ps','-q'],text=True,timeout=45).strip(),'E_ACTIVE_JOB','Another analysis is active')
    tag='capability-'+uuid.uuid4().hex;record=dict(status='running',label=tag,max_wall_seconds=10800,lock_sha256=sha256(CASE/'lock.json'),worker_sha256=sha256(__file__))
    write_json(out/'supervisor.json',record)
    with process.runtime_session(),(out/'stdout.log').open('wb') as log,(out/'stderr.log').open('wb') as err:
        child=subprocess.Popen([sys.executable,'-X','utf8',str(Path(__file__).resolve()),'--worker','--output',str(out)],stdout=log,stderr=err,cwd=ROOT,
            env={**os.environ,'BIOPACK_CONSOLE_JOB_ID':tag},creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            child.wait(timeout=10800);record.update(status='worker_finished',returncode=child.returncode)
        except (subprocess.TimeoutExpired,KeyboardInterrupt):
            subprocess.run(['taskkill','/PID',str(child.pid),'/T','/F'],capture_output=True)
            record['status']='interrupted_or_timeout'
        finally:
            ids=process.check_output(['docker','ps','-q','--filter','label=biopack.console.job='+tag],text=True,timeout=45).split()
            for cid in ids:process.run(['docker','rm','--force',cid],check=True,timeout=45)
            record['owned_containers_cleaned']=ids;write_json(out/'supervisor.json',record)
    print(json.dumps(record),flush=True)


if __name__=='__main__':main()
