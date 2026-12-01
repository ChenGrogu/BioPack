"""Follow-up: separate scalar dtype from sparsity; quote the native coefficient name."""
from pathlib import Path
from datetime import datetime, timezone
import json
import shutil
import sys
import time
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.study import verify_files
from evaluation.bounded_native_container_v3 import run as bounded_run


def comparisons(path, reference):
    a=pd.read_csv(path,sep='\t');b=pd.read_csv(reference,sep='\t')
    np.testing.assert_array_equal(a.name,b.name)
    fields={}
    for name in ('lfc','f_statistic','pval','adj_pval'):
        close=np.isclose(a[name],b[name],rtol=1e-6,atol=1e-8,equal_nan=True)
        fields[name]=dict(outside_tolerance=int((~close).sum()),features=a.loc[~close,'name'].tolist(),max_absolute=float((a[name]-b[name]).abs().max()))
    return dict(status='passed' if all(v['outside_tolerance']==0 for v in fields.values()) else 'failed',rtol=1e-6,atol=1e-8,fields=fields)


def generated_comparison(native_path, core_path):
    a=pd.read_csv(native_path,sep='\t');b=pd.read_csv(core_path,sep='\t')
    np.testing.assert_array_equal(a.name,b.feature_id)
    fields={}
    for native,public in [('lfc','effect'),('f_statistic','statistic'),('pval','pvalue'),('adj_pval','padj')]:
        close=np.isclose(a[native],b[public],rtol=1e-6,atol=1e-8,equal_nan=True)
        fields[public]=dict(outside_tolerance=int((~close).sum()),features=b.loc[~close,'feature_id'].tolist())
    return dict(status='passed' if all(v['outside_tolerance']==0 for v in fields.values()) else 'failed',rtol=1e-6,atol=1e-8,fields=fields)


def main():
    base=ROOT/'artifacts/gpb-prospective-20261129';out=base/'glmgampoi-numeric-diagnostic-02'
    gate=read_json(base/'followup-queue-01/report.json')
    require(gate['status']=='completed_inspect_scientific_reports','E_PREREQUISITE','Serial follow-up queue must finish first')
    previous=base/'glmgampoi-numeric-diagnostic-01/report.json'
    require(read_json(previous)['status']=='completed_diagnostic_not_acceptance','E_PREREQUISITE','Finish initial diagnosis unchanged')
    out.mkdir(exist_ok=False)
    qualification=ROOT/'artifacts/gpb-core-completion-20261129/glmgampoi-native-qualification-01'
    native=read_json(qualification/'plan.json')['image_id']
    state=read_json(base/'batch-01/glmgampoi__generic_agent/state.json')
    images={'native':native,'generated':state['image_id']}
    req_path=qualification/'inputs/bottomly_21_mice/request.json';req=read_json(req_path)
    reference=qualification/'runs/bottomly_21_mice/native-result.tsv'
    adapter_outputs={arm:base/('batch-01/glmgampoi__'+arm)/repair/'docker-0/core.tsv'
                     for arm,repair in [('generic_agent','repair-01'),('full','repair-00')]}
    code=out/'code';code.mkdir()
    original_py=qualification/'code/glmgampoi_native_qualification.py'
    original_r=qualification/'code/glmgampoi_native_qualification.R'
    shutil.copyfile(original_py,code/original_py.name)
    r=original_r.read_text(encoding='utf8')
    marker="samples<-read.delim(args[2],row.names=1,check.names=FALSE,colClasses='character')"
    require(r.count(marker)==1,'E_CODE','Diagnostic insertion must be unique')
    r=r.replace(marker,"mode<-Sys.getenv('BIOPACK_DIAGNOSTIC_MODE')\nif(mode=='dense_double')storage.mode(y)<-'double'\nwriteLines(typeof(y),file.path(dirname(args[3]),'input-dtype.txt'))\n"+marker)
    old="result<-test_de(fit,contrast=contrast,pval_adjust_method='BH',sort_by=NULL,n_max=Inf,max_lfc=Inf)"
    require(r.count(old)==1,'E_CODE','Diagnostic contrast branch must be unique')
    r=r.replace(old,"if(mode=='dense_named_quoted'){\n coefficient<-paste0(intToUtf8(96),colnames(design)[which(contrast==1)],intToUtf8(96))\n result<-do.call(test_de,list(fit=fit,contrast=coefficient,pval_adjust_method='BH',sort_by=NULL,n_max=Inf,max_lfc=Inf))\n}else{\n "+old+"\n}")
    (code/original_r.name).write_text(r,encoding='utf8')
    files={str(p):sha256(p) for p in [Path(__file__),original_py,original_r,reference,req_path,*code.iterdir()]}
    files.update({str(p):sha256(p) for p in adapter_outputs.values()})
    files[str(previous)]=sha256(previous)
    for d in req['inputs'].values():files[str(req_path.parent/d['path'])]=d['sha256']
    plan=dict(created_utc=datetime.now(timezone.utc).isoformat(),images=images,modes=['dense_double','dense_named_quoted'],files=files,
        frozen_original_batch_sha256=sha256(base/'batch-01/batch.json'),purpose='Separate installation/physical representation/contrast-form diagnostic; no adapter edits or replacement of original reference',
        request=str(req_path),rtol=1e-6,atol=1e-8,timeout_seconds_each=1800,max_runs=4,
        prior_observation='Dense 2/4 threads matched original; sparse matched generated outputs. Sparse conversion also changes integer input to double. Test dtype separately. Earlier named-contrast calls failed on an unquoted slash in the condition coefficient; preserve those errors and use a quoted native coefficient here.')
    write_json(out/'plan.json',plan)
    record=dict(status='running',plan_sha256=sha256(out/'plan.json'),runs=[],original_verdicts_changed=False)
    save=lambda:write_json(out/'report.json',record);save()
    with process.runtime_session():
        require(not process.check_output(['docker','ps','-q'],text=True,timeout=30).strip(),'E_ACTIVE_JOB','Serial analyses required')
        for env,image in images.items():
            for mode in plan['modes']:
                result_dir=out/(env+'__'+mode);result_dir.mkdir()
                threads=4 if mode=='dense_numeric_4threads' else 2
                row=dict(environment=env,mode=mode,threads=threads,status='running');record['runs'].append(row);save();tick=time.monotonic()
                cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL',
                    '--security-opt','no-new-privileges','--cpus',str(threads),'--memory','4096m','--pids-limit','256','--tmpfs','/tmp:rw,size=256m',
                    '-e','HOME=/tmp','-e','TMPDIR=/tmp','-e','OMP_NUM_THREADS='+str(threads),'-e','OPENBLAS_NUM_THREADS='+str(threads),'-e','BIOPACK_DIAGNOSTIC_MODE='+mode]
                for source,target,ro in [(req_path.parent,'/inputs',True),(code,'/reference',True),(result_dir,'/outputs',False)]:
                    cmd+=['--mount',f'type=bind,source={source},target={target}'+(',readonly' if ro else '')]
                cmd+=['--entrypoint','python',image,'/reference/'+original_py.name,'/inputs/request.json','/outputs']
                row['command']=cmd;save()
                try:
                    verify_files(files)
                    with (result_dir/'runtime.log').open('w',encoding='utf8') as log:done=bounded_run(cmd,log,1800,row,checkpoint=save)
                    require(done.returncode==0,'E_EXECUTION','Diagnostic call failed')
                    row.update(status='executed',comparison_to_original=comparisons(result_dir/'native-result.tsv',reference),
                        comparison_to_generated={arm:generated_comparison(result_dir/'native-result.tsv',path) for arm,path in adapter_outputs.items()},
                        result_sha256=sha256(result_dir/'native-result.tsv'))
                except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_DIAGNOSTIC'),error=str(exc))
                row['elapsed_seconds']=time.monotonic()-tick;save();print(env,mode,row['status'],flush=True)
    record.update(status='completed_diagnostic_not_acceptance',ended_utc=datetime.now(timezone.utc).isoformat())
    save()


if __name__=='__main__':main()
