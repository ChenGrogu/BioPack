"""New bounded native repeats; immutable scientific scripts and previous verdicts.

MultiVI is invoked directly, without Python observer imports or callbacks.
The second pycisTopic input uses the previously tested stage observer unchanged.
"""
import argparse
import copy
from datetime import datetime, timezone
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.study import verify_files
from evaluation.bounded_native_container_v3 import run as native_run
from evaluation.formal_serial_recovery_v3 import idle
from evaluation.pycistopic_bounded_diagnostic_v3 import runtime_identity
from evaluation.failure_diagnostics_20261127 import command as pyci_command, PYCI, MULTIVI
from evaluation.multivi_compare import compare as adapter_compare

OLD=ROOT/'artifacts/formal-recovery-20261126'
PREVIOUS=ROOT/'artifacts/training-recovery-20261127'
DATASET='pbmc_granulocyte_sorted_10k'


def redirect_multivi_command(original, stage):
    """Keep native import order, environment, image and input paths unchanged."""
    require(original[:2]==['docker','run'],'E_COMMAND','Expected recorded Docker call')
    stage=Path(stage); argv=['docker','run']; i=2
    expected_mounts={'/outputs':stage/'output','/work':stage/'work','/cache':stage/'work','/reference':stage/'code'}
    seen=set()
    while i<len(original):
        token=original[i]
        if token=='--rm':i+=1;continue
        if token in ('--name','--label'):
            if token=='--label': require(original[i+1].startswith('biopack.reference.owner='),'E_OWNERSHIP','Unexpected historical owner label')
            i+=2;continue
        if token=='--mount':
            fields=original[i+1].split(','); parsed=dict(x.split('=',1) for x in fields if '=' in x)
            dest=parsed.get('target')
            if dest in expected_mounts:
                require(dest not in seen,'E_PATH','Duplicate recorded mount');seen.add(dest)
                fields=['source='+str(expected_mounts[dest]) if x.startswith('source=') else x for x in fields]
            argv.extend([token,','.join(fields)]);i+=2;continue
        argv.append(token);i+=1
    require(seen==set(expected_mounts),'E_PATH','Missing recorded native mount')
    position=argv.index('--entrypoint')
    require(argv[position:]==['--entrypoint','python',MULTIVI,'/reference/multivi_original_full.py','/request.json','/outputs'],
            'E_COMMAND','Direct frozen original entrypoint required; no observer')
    return argv


def native_pair(left,right):
    import numpy as np
    import pandas as pd
    left,right=Path(left),Path(right)
    a=pd.read_csv(left/'reference.tsv',sep='\t',index_col=0)
    b=pd.read_csv(right/'reference.tsv',sep='\t',index_col=0)
    require(a.index.is_unique and a.index.equals(b.index) and a.columns.equals(b.columns),'E_ID','Native identity/order differs')
    for role in ('rna','atac'):
        require((left/(role+'_features.txt')).read_bytes()==(right/(role+'_features.txt')).read_bytes(),
                'E_FEATURE','Native selected features differ')
    x,y=a.to_numpy(),b.to_numpy()
    require(x.shape==y.shape and np.isfinite(x).all() and np.isfinite(y).all(),'E_OUTPUT','Invalid native embedding')
    valid=np.isclose(x,y,rtol=1e-4,atol=1e-5)
    return dict(status='passed' if valid.all() else 'failed',cells=len(a),dimensions=a.shape[1],
        ordered_ids_and_features='exact',rtol=1e-4,atol=1e-5,mismatched_coordinates=int((~valid).sum()),
        total_coordinates=int(x.size),max_absolute_difference=float(np.abs(x-y).max()),
        left_sha256=sha256(left/'reference.tsv'),right_sha256=sha256(right/'reference.tsv'))


def binary_metadata(path):
    import h5py
    import numpy as np
    import anndata as ad
    a=ad.read_h5ad(path,backed='r')
    try:
        require(a.obs_names.is_unique and a.var_names.is_unique,'E_ID','Duplicate full-input identities')
        shape=list(a.shape)
    finally:a.file.close()
    with h5py.File(path,'r') as f:
        x=f['X'];require(isinstance(x,h5py.Group) and x.attrs.get('encoding-type')=='csr_matrix','E_MATRIX','Expected recorded sparse CSR binary representation')
        require(list(x.attrs['shape'])==shape,'E_SHAPE','Sparse shape differs')
        data=x['data'];nnz=0
        for start in range(0,len(data),1000000):
            block=data[start:start+1000000]
            require(np.isfinite(block).all() and np.isin(block,[0,1]).all(),'E_SCALE','Full input is not finite binary observations')
            nnz+=int(np.count_nonzero(block))
    return dict(cells=shape[0],regions=shape[1],nnz=nnz,all_stored_values_checked=True,sparse_not_densified=True)


def prepare(output):
    out=Path(output).resolve();out.mkdir(parents=True,exist_ok=False)
    historical=OLD/'multiome-original-references-03';hist_report=read_json(historical/'report.json')
    source=hist_report['runs'][1]
    require(source['dataset']==DATASET,'E_SELECTION','Expected the second complete MultiVI input')
    hist=Path(source['output']);m=out/'multivi-unobserved';(m/'code').mkdir(parents=True)
    original=historical/'code/multivi_original_full.py'
    source_hashes=read_json(historical/'protocol.json')['reference_files'];verify_files(source_hashes)
    shutil.copyfile(original,m/'code'/original.name)
    reqpath=hist/'original-request.json';require(sha256(reqpath)==source['request_sha256'],'E_CHECKSUM','Historical request changed')
    req=read_json(reqpath)
    require(req['execution']==dict(seed=17,cpus=4,memory_mb=12288,timeout_seconds=7200,network=False),
            'E_RESOURCE','Unexpected original MultiVI limits')
    observed=PREVIOUS/'multivi-complete-01/reference_1/output'
    paths=[Path(__file__),historical/'report.json',historical/'protocol.json',reqpath,original,m/'code'/original.name,
           hist/'reference.tsv',hist/'rna_features.txt',hist/'atac_features.txt',hist/'reference-history.json',hist/'record.json',
           observed/'reference.tsv',observed/'rna_features.txt',observed/'atac_features.txt']
    for item in source['input_staging']:
        require(sha256(item['copy'])==item['sha256'],'E_CHECKSUM','Historical SSD input changed');paths.append(Path(item['copy']))
    for p in (hist/'adapter-result-copy').iterdir():
        if p.is_file():paths.append(p)
    for name in ('bounded_native_container.py','bounded_native_container_v3.py','native_container.py',
                 'formal_serial_recovery_v3.py','formal_runtime_memory_recovery.py','pycistopic_bounded_diagnostic_v3.py',
                 'failure_diagnostics_20261127.py','multivi_compare.py'):
        paths.append(ROOT/'evaluation'/name)
    # Source and data are fixed before either new fit starts.
    prior=OLD/'pycistopic-original-references-06/report.json';pc=read_json(prior)['runs'][1]
    require(pc['dataset']==DATASET,'E_SELECTION','Expected second pycisTopic input')
    inputs=Path(pc['output'])/'inputs';pc_req=inputs/'atac_request.json';pc_matrix=inputs/'atac_binary.h5ad'
    require(sha256(pc_req)==pc['request_sha256'] and sha256(pc_matrix)==pc['input_staging']['sha256'],
            'E_CHECKSUM','Second native input binding changed')
    require(read_json(pc_req)['inputs']['matrix']['sha256']==sha256(pc_matrix),'E_CHECKSUM','Matrix/request binding differs')
    info=binary_metadata(pc_matrix);require(info['cells']==11898,'E_SELECTION','Unexpected second capture size')
    p=out/'pycistopic-second';(p/'code').mkdir(parents=True)
    for name in ('pycistopic_original.py','pycistopic_stage_trace.py'):
        src=ROOT/'evaluation'/name;shutil.copyfile(src,p/'code'/name);paths.extend([src,p/'code'/name])
        require(sha256(src)==sha256(PREVIOUS/'pycistopic-low-overhead-05/code'/name),'E_FROZEN','First/second native scientific code differs')
    paths.extend([prior,pc_req,pc_matrix,PREVIOUS/'pycistopic-low-overhead-05/report.json'])
    for directory in ('biopack','task_specs','data_types','protocol','runtimes'):
        paths.extend(x for x in (ROOT/directory).rglob('*') if x.is_file() and x.suffix in ('.py','.json','.yaml') and '__pycache__' not in x.parts)
    files={str(x):sha256(x) for x in paths};verify_files(files)
    stages=[dict(id='multivi_unobserved',folder=str(m),image=MULTIVI,seconds=7200,
        command=redirect_multivi_command(source['command'],m),request=str(reqpath),request_sha256=sha256(reqpath),
        historical_native=str(hist),observed_native=str(observed),adapter=str(hist/'adapter-result-copy'),
        requested_execution=req['execution'],python_observer=False,full_input=True),
        dict(id='pycistopic_second',folder=str(p),image=PYCI,seconds=7200,inputs=str(inputs),request=str(pc_req),
        request_sha256=sha256(pc_req),input_sha256=sha256(pc_matrix),input_metadata=info,
        requested_execution=read_json(pc_req)['execution'],actual_limits=dict(cpus=2,memory_mb=24576,network=False,native_cgs_cpus=1),
        n_iter=150,n_topics=30,seed=17,stage_observer_unchanged=True,full_input=True)]
    write_json(out/'protocol.json',dict(status='frozen_before_execution',created_utc=datetime.now(timezone.utc).isoformat(),
        files=files,stages=stages,serial=True,per_call_deadline_seconds=7200,primary_results_changed=False,
        new_model_calls=0,new_images=0,scientific_algorithm_edits=0,scope='Development native repeats, not automatic packaging or biological validation'))
    print(out/'protocol.json',flush=True)


def audit_pycis(stage):
    import anndata as ad
    import numpy as np
    import pandas as pd
    folder=Path(stage['folder']);output=folder/'output';receipt=read_json(output/'receipt.json')
    require(receipt['status']=='passed' and receipt['request_sha256']==stage['request_sha256'] and
            receipt['reference_sha256']==sha256(output/'reference.tsv') and receipt['script_sha256']==sha256(folder/'code/pycistopic_original.py'),
            'E_EVIDENCE','Native receipt binding differs')
    a=ad.read_h5ad(Path(stage['inputs'])/'atac_binary.h5ad',backed='r')
    try:
        t=pd.read_csv(output/'reference.tsv',sep='\t',index_col=0)
        require(t.index.is_unique and t.index.equals(a.obs_names) and t.shape==(a.n_obs,30) and
                (a.n_obs,a.n_vars)==(receipt['cells'],receipt['regions']),'E_ID','Native shape or identity differs')
    finally:a.file.close()
    x=t.to_numpy();require(np.isfinite(x).all() and (x>=0).all(),'E_OUTPUT','Invalid native topic probabilities')
    np.testing.assert_allclose(x.sum(axis=1),1,rtol=1e-6,atol=1e-8)
    params=pd.read_csv(output/'native-parameters.tsv',sep='\t',index_col=0,dtype=str)['Parameter'].to_dict()
    require(int(params['n_iter'])==150 and int(params['n_topics'])==30 and int(params['random_state'])==17,'E_PARAMETER','Original CGS parameters changed')
    workers=list(output.glob('worker-*.jsonl'));require(len(workers)==1,'E_TRACE','One native model required')
    import json
    events=[json.loads(line) for line in workers[0].read_text().splitlines()]
    require([e['invocation'] for e in events if e['event']=='return' and e['function']=='_sample_topics']==list(range(150))
            and any(e['event']=='worker_finished' for e in events),'E_TRACE','Incomplete original CGS fit')
    return dict(status='passed_native_output_audit',cells=len(t),topics=30,regions=receipt['regions'],iterations=150,
        ordered_ids='exact',maximum_probability_sum_error=float(np.abs(x.sum(axis=1)-1).max()),native_parameters=params,
        final_resources=read_json(output/'observer-resources.json'),model_pickle_loaded=False,packaging_acceptance=False)


def execute(output):
    out=Path(output).resolve();require(not (out/'report.json').exists(),'E_OUTPUT_EXISTS','Never replace an earlier attempt')
    protocol=read_json(out/'protocol.json');record=dict(status='running_serial_native_checks',started_utc=datetime.now(timezone.utc).isoformat(),
        protocol_sha256=sha256(out/'protocol.json'),stages=[],completed_native_fits=0,primary_results_changed=False)
    def save():write_json(out/'report.json',record)
    save()
    try:
        with process.runtime_session():
            for stage in protocol['stages']:
                verify_files(protocol['files']);idle()
                require(shutil.disk_usage('C:/').free>5*1024**3 and shutil.disk_usage(ROOT).free>8*1024**3,'E_HOST_STORAGE','Native replay reserve insufficient')
                folder=Path(stage['folder']);target=folder/'output';target.mkdir();work=folder/'work';work.mkdir()
                row=dict(id=stage['id'],status='running',output=str(target),completed_native_fit=False)
                record['stages'].append(row);save();start=time.monotonic()
                try:
                    row['runtime_identity_before']=runtime_identity();save()
                    if stage['id']=='multivi_unobserved':cmd=stage['command']
                    else:
                        inputs=Path(stage['inputs'])
                        cmd=pyci_command(PYCI,inputs,folder/'code',inputs,target,work,24576,2,'/opt/reference-env/bin/python',
                            'pycistopic_stage_trace.py',['/inputs/atac_request.json','/outputs'],dict(OMP_NUM_THREADS=1,OPENBLAS_NUM_THREADS=1))
                    with (folder/'runtime.log').open('w',encoding='utf8') as log:
                        done=native_run(cmd,log,stage['seconds'],row,checkpoint=save)
                    row['runtime_identity_after']=runtime_identity()
                    require(done.returncode==0,'E_EXECUTION','Native process did not complete')
                    if stage['id']=='multivi_unobserved':
                        meta=read_json(target/'record.json')
                        require(meta['cells']==11898 and meta['adapter_imported'] is False,'E_EVIDENCE','Incomplete direct original fit')
                        row['native_comparisons']={}
                        for name,key in [('historical_unobserved','historical_native'),('previous_observed','observed_native')]:
                            row['native_comparisons'][name]=native_pair(target,stage[key])
                        try:row['adapter_comparison']=adapter_compare(stage['adapter'],target)
                        except Exception as exc:row['adapter_comparison']=dict(status='failed',error=str(exc))
                        history=read_json(target/'reference-history.json')
                        row['epochs_by_metric']={k:len(v['index']) for k,v in history.items()}
                        row['status']='completed_unobserved_native_repeat'
                    else:
                        row['output_audit']=audit_pycis(stage);row['status']='completed_second_input_native_fit'
                    row['completed_native_fit']=True;record['completed_native_fits']+=1
                except Exception as exc:
                    row.update(status='failed',code=getattr(exc,'code','E_NATIVE_CHECK'),error=str(exc))
                    if row['code'].startswith(('E_HOST','E_RUNTIME_HOST','E_ACTIVE','E_USER','E_FROZEN','E_OWNERSHIP')):raise
                finally:
                    row.update(elapsed_seconds=time.monotonic()-start,ended_utc=datetime.now(timezone.utc).isoformat(),
                        output_files={str(p):sha256(p) for p in target.rglob('*') if p.is_file()})
                    save();print(row['id'],row['status'],flush=True)
        verify_files(protocol['files']);record['status']='terminal_check_individual_stage_results'
    except Exception as exc:record.update(status='blocked_remaining_not_run',code=getattr(exc,'code','E_QUEUE'),error=str(exc))
    record['ended_utc']=datetime.now(timezone.utc).isoformat();save();print(record['status'],flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['prepare','run']);parser.add_argument('--output',required=True)
    args=parser.parse_args();(prepare if args.action=='prepare' else execute)(args.output)
