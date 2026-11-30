"""Replay frozen annotation requests through native SIF runtimes in Docker helpers.

This is explicitly nested, non-root runtime evidence. It is not native HPC
validation and does not count reuse of an independent output as another fit.
"""
import argparse
import time
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pandas as pd
from biopack import process
from biopack.arena import verify,archive_source_ids
from biopack.common import read_json,write_json,sha256,require,plugin,resolve
from biopack.execution import run
from biopack.validation import validate_inputs,validate_output


def compare(actual,expected):
    columns=['object_id','label','assignment_status','score','score_kind']
    left=pd.read_csv(actual,sep='\t',dtype=str,keep_default_na=False)
    right=pd.read_csv(expected,sep='\t',dtype=str,keep_default_na=False)
    require(set(columns)<=set(left) and set(columns)<=set(right),'E_REFERENCE','Missing annotation fields')
    require(len(right)>0 and right.object_id.is_unique and left.object_id.is_unique,'E_REFERENCE','Empty/duplicate reference identity')
    require(left[columns].equals(right[columns]),'E_REFERENCE','SIF output differs from original-method reference')
    return {'status':'passed','comparison':'Exact ordered IDs, labels, status, score nullness/value and meaning',
            'reference_sha256':sha256(expected),'observations':len(right),'additional_independent_fits':0}


def execute(lock_path,images,references,helpers,destination):
    lock_path=Path(lock_path).resolve();images=Path(images).resolve();references=Path(references).resolve()
    destination=Path(destination).resolve();require(not destination.exists(),'E_OUTPUT_EXISTS','Use a new SIF attempt directory')
    lock=read_json(lock_path);verify(lock)
    receipt=read_json(images/'image-artifacts.json');sif=images/'image.sif';archive=images/'image.docker.tar'
    require(sha256(sif)==receipt['sif']['sha256'] and sha256(archive)==receipt['docker_archive']['sha256'],'E_CHECKSUM','Image content changed')
    _,identities=archive_source_ids(archive)
    require(lock['runtimes'][0]['image'] in identities,'E_IMAGE','SIF is not from the tested OCI image')
    refs=read_json(references/'report.json');require(refs['status']=='passed','E_REFERENCE','Independent comparisons must pass first')
    reference_files={}
    for ds in lock['datasets']:
        for method in lock['methods']:
            rows=[r for r in refs['runs'] if r['dataset']==ds['id'] and r['method']==method['id']]
            require(len(rows)==1 and rows[0]['status']=='passed','E_REFERENCE','Missing accepted independent fit')
            path=references/ds['id']/method['id']/'original.tsv';reference_files[str(path)]=sha256(path)
    require(set(helpers)=={'apptainer','singularity'},'E_RUNTIME','Both named SIF runtimes required')
    for runtime,image in helpers.items():
        actual=process.check_output(['docker','image','inspect',image,'--format','{{.Id}}'],text=True).strip()
        require(actual==image,'E_IMAGE','Helper must be an existing immutable Docker image ID')
    destination.mkdir(parents=True)
    protocol={'lock_sha256':sha256(lock_path),'script_sha256':sha256(__file__),'sif_sha256':sha256(sif),
              'reference_report_sha256':sha256(references/'report.json'),'reference_files':reference_files,'helpers':helpers,
              'comparison':'Exact identity/labels/status/score; same rule as prior frozen independent-reference protocol',
              'scope':'Native SIF in non-root offline Docker Linux helpers inside dedicated WSL; not direct-host/HPC validation'}
    write_json(destination/'protocol.json',protocol);results=[]
    for runtime,helper in helpers.items():
        host_block=False
        for ds in lock['datasets']:
            for method in lock['methods']:
                verify(lock)
                require(sha256(__file__)==protocol['script_sha256'] and sha256(sif)==protocol['sif_sha256'],'E_CHECKSUM','SIF evaluator or image changed')
                require(sha256(references/'report.json')==protocol['reference_report_sha256'],'E_CHECKSUM','Reference report changed')
                ref=references/ds['id']/method['id']/'original.tsv'
                require(sha256(ref)==reference_files[str(ref)],'E_CHECKSUM','Frozen original output changed')
                output=destination/runtime/ds['id']/method['id'];start=time.monotonic()
                row={'runtime':runtime,'method':method['id'],'dataset':ds['id'],'status':'not_run','comparison':None,'metrics':None,'output':str(output)}
                if host_block:
                    row.update(status='blocked',reason='Prior host launch failure')
                else:
                    try:
                        result=run(method['tool'],ds['request'],output,runtime,image=str(sif),tool_record=method['record'],runtime_helper=helper)
                        row.update(status=result['status'],errors=result.get('errors',[]))
                        if any(e.get('code') in ('E_RUNTIME_HOST','E_RUNTIME_MISSING','E_IMAGE') for e in row['errors']):
                            host_block=True;row['status']='blocked'
                        if result['status']=='passed':
                            require(result['tool']==method['tool'] and result['version']==method['record']['version'],'E_VERSION','Wrong method identity/version')
                            req=read_json(ds['request']);_,data=validate_inputs(req,Path(ds['request']).parent)
                            validate_output(req,data,result['outputs']['core'],output)
                            row['comparison']=compare(resolve(output,result['outputs']['core']['path']),ref)
                            metric=lock['metric'];row['metrics']=plugin(metric['entrypoint'])(req,data,result,output,metric['parameters'],assets=metric['assets'])
                            row['result_sha256']=sha256(output/'result.json')
                    except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_EXECUTION'),error=str(exc))
                row['elapsed_seconds']=time.monotonic()-start;results.append(row)
                write_json(destination/'report.json',{'status':'running','runs':results})
    verify(lock)
    report={'status':'passed' if all(r['status']=='passed' for r in results) else 'incomplete','runs':results,
            'planned':len(results),'passed':sum(r['status']=='passed' for r in results),'scope':protocol['scope'],
            'direct_host_sif':'not_run','independent_fit_count_added':0,'model_calls':0}
    write_json(destination/'report.json',report)
    return {k:v for k,v in report.items() if k!='runs'}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--lock',required=True);p.add_argument('--images',required=True)
    p.add_argument('--references',required=True);p.add_argument('--helpers',required=True);p.add_argument('--output',required=True)
    a=p.parse_args();print(execute(a.lock,a.images,a.references,read_json(a.helpers),a.output))
