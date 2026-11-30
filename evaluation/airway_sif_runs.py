"""Actual SIF analyses via explicitly identified Linux helpers on Windows.

These are nested runtime experiments, never bare-metal or native WSL evidence.
Compare to already computed independent reference outputs without refitting.
"""
import argparse
import json
import time
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd
from biopack import process
from biopack.arena import verify,archive_source_ids
from biopack.common import read_json,write_json,sha256,require
from biopack.execution import run


def execute(lock_path,images,references,destination,runtimes):
    lock=read_json(lock_path);verify(lock);images=Path(images).resolve();destination=Path(destination).resolve()
    require(not destination.exists(),'E_OUTPUT_EXISTS','Use a fresh runtime attempt')
    receipt=read_json(images/'image-artifacts.json');sif=images/'image.sif'
    require(receipt['sif']['status']=='passed' and sha256(sif)==receipt['sif']['sha256'],'E_CHECKSUM','SIF differs from conversion receipt')
    archive=images/'image.docker.tar'
    require(sha256(archive)==receipt['docker_archive']['sha256'],'E_CHECKSUM','OCI archive changed')
    _,source_ids=archive_source_ids(archive)
    require(lock['runtimes'][0]['image'] in source_ids,'E_IMAGE','SIF source differs from tested Docker image')
    refs=read_json(Path(references)/'report.json');require(refs['status']=='passed','E_REFERENCE','Independent upstream comparisons must pass first')
    destination.mkdir(parents=True);rows=[]
    helper_tags={'singularity':'biopack/singularity-helper:4.6.0','apptainer':'biopack/sif-builder:1.5.5'}
    frozen={'lock_sha256':sha256(lock_path),'sif_sha256':sha256(sif),'independent_report_sha256':sha256(Path(references)/'report.json'),'rtol':1e-6,'atol':1e-8,'scope':'Native SIF inside non-root offline Docker helper; not direct host/HPC execution','helpers':{}}
    for runtime in runtimes:
        info=json.loads(process.check_output(['docker','image','inspect',helper_tags[runtime]],text=True))[0]
        frozen['helpers'][runtime]=info['Id']
    write_json(destination/'protocol.json',frozen)
    for runtime in runtimes:
        for ds in lock['datasets']:
            for method in lock['methods']:
                verify(lock)
                output=destination/runtime/ds['id']/method['id']
                row={'runtime':runtime,'dataset':ds['id'],'method':method['id'],'status':'not_run','comparison':None,'output':str(output)}
                start=time.monotonic()
                try:
                    result=run(method['tool'],ds['request'],output,runtime,image=str(sif),runtime_helper=frozen['helpers'][runtime])
                    row.update(status=result['status'],errors=result.get('errors',[]))
                    if result['status']=='passed':
                        reference=next(x for x in refs['runs'] if x['method']==method['id'] and x['dataset']==ds['id'])
                        ref_path=Path(reference['output'])/'reference.tsv'
                        require(sha256(ref_path)==reference['comparison']['reference_sha256'],'E_CHECKSUM','Independent reference output changed')
                        expected=pd.read_csv(ref_path,sep='\t',index_col=0)
                        actual=pd.read_csv(output/result['outputs']['core']['path'],sep='\t',index_col='feature_id')
                        np.testing.assert_array_equal(actual.index,expected.index)
                        require(actual.effect_kind.eq('log2_fold_change').all(),'E_OUTPUT','Wrong effect semantics')
                        columns={'effect':'log2FoldChange','statistic':'stat','pvalue':'pvalue','padj':'padj'} if method['id']=='pydeseq2' else {'effect':'logFC','statistic':'F','pvalue':'PValue','padj':'FDR'}
                        differences={}
                        for public,native in columns.items():
                            left,right=actual[public].to_numpy(),expected[native].to_numpy()
                            np.testing.assert_allclose(left,right,rtol=1e-6,atol=1e-8,equal_nan=True)
                            finite=np.isfinite(left)&np.isfinite(right)
                            differences[public]=float(np.abs(left[finite]-right[finite]).max()) if finite.any() else None
                        np.testing.assert_array_equal(actual.test_status,np.where(expected[columns['padj']].notna(),'tested','filtered_or_unestimable'))
                        row['comparison']={'status':'passed','against':'Previously computed independent direct-upstream output; no additional independent fit counted','reference_sha256':sha256(ref_path),'max_absolute_difference':differences}
                except Exception as exc:row.update(status='failed',error=str(exc))
                row['elapsed_seconds']=time.monotonic()-start;rows.append(row)
                write_json(destination/'report.json',{'status':'running','runs':rows})
    summary={'status':'passed' if all(r['status']=='passed' for r in rows) else 'incomplete','runs':rows,'passed':sum(r['status']=='passed' for r in rows),'planned':len(runtimes)*len(lock['methods'])*len(lock['datasets']),'direct_host_singularity':'blocked_project_wsl_io_error','scope':frozen['scope'],'model_calls':0}
    write_json(destination/'report.json',summary);return {k:v for k,v in summary.items() if k!='runs'}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--lock',required=True);p.add_argument('--images',required=True);p.add_argument('--references',required=True);p.add_argument('--output',required=True);p.add_argument('--runtimes',nargs='+',choices=['singularity','apptainer'],default=['singularity','apptainer'])
    a=p.parse_args();print(json.dumps(execute(a.lock,a.images,a.references,a.output,a.runtimes),indent=2))
