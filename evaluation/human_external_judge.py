"""Real-operator submissions use the frozen scientific checks and comparators.

No model/supervisor record is fabricated for human work. Actual operator time
comes from the stopped activity journal; scientific tests execute afresh.
"""
import argparse
import importlib
import json
import os
from pathlib import Path
import re
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.execution import run
from biopack.study import verify_files
from biopack.validation import validate_inputs,validate_output
from biopack.arena import archive_source_ids
from evaluation.experiment_storage import run_with_receipt
from evaluation.experiment_judge import native_bulk
from evaluation.human_baseline_log import report as activity_report,events


def review_journal(folder,case,limit,lock):
    journal,rows=events(folder);summary=activity_report(folder)
    require(summary['status']=='stopped','E_HUMAN_INCOMPLETE','Real operator must finish the activity journal')
    require(rows and len(rows)>=2,'E_HUMAN_INCOMPLETE','A start and stop activity interval are required')
    require(journal['assistance_policy'] in ('no_code_generation_llm','human_plus_llm'),'E_HUMAN_POLICY','Unknown assistance group')
    packet=Path(journal['casepack_manifest']);require(sha256(packet)==journal['casepack_sha256'],'E_FROZEN','Issued human casepack changed')
    public=read_json(packet);require(public['case']==case,'E_CASE','Operator journal belongs to another case')
    require(public['automatic_lock_sha256']==sha256(lock),'E_FROZEN','Human packet does not bind the same frozen experiment')
    require(summary['closed_wall_seconds']<=limit,'E_HUMAN_BUDGET','Real recorded wall budget exceeded; retain as over-budget result')
    return dict(activity=summary,assistance=journal['assistance_policy'],operator_id=journal['operator_id'],
                identity_and_assistance_evidence='operator_declared_not_independently_proven',
                casepack_manifest_sha256=journal['casepack_sha256'])


def checked_file(base,descriptor):
    path=(base/descriptor['path']).resolve()
    require(path.is_file() and sha256(path)==descriptor['sha256'],'E_CHECKSUM','Human submission file missing or changed')
    return path


def judge(lock_path,case_id,submission,journal,output):
    lock_path=Path(lock_path).resolve();submission=Path(submission).resolve();output=Path(output).resolve()
    require(not output.exists(),'E_OUTPUT_EXISTS','Use a new human judging attempt directory');output.mkdir(parents=True)
    record=dict(status='not_run',case=case_id,group='human_unreviewed',planned=4,runs=[],human_measurements=None,
                attempted_analysis_calls=0,completed_container_analyses=0,model_calls=None,monetary_cost=None,driver_sha256=sha256(__file__))
    write_json(output/'report.json',record);start=time.monotonic()
    try:
        lock=read_json(lock_path);verify_files(lock['files']);case=next(c for c in lock['cases'] if c['id']==case_id)
        human=review_journal(Path(journal),case_id,lock['budgets']['max_wall_seconds'],lock_path)
        record.update(group=human['assistance'],human_measurements=human,lock_sha256=sha256(lock_path),submission_sha256=sha256(submission))
        doc=read_json(submission);require(doc['case']==case_id,'E_CASE','Submission belongs to another case')
        require(re.fullmatch('sha256:[a-f0-9]{64}',doc['image_id']),'E_IMAGE','Pinned actual Docker image ID required')
        source=checked_file(submission.parent,doc['source_archive']);tool_path=checked_file(submission.parent,doc['tool_record'])
        oci=checked_file(submission.parent,doc['docker_archive']);sif=checked_file(submission.parent,doc['sif'])
        _,identities=archive_source_ids(oci);require(doc['image_id'] in identities,'E_IMAGE','OCI archive differs from submitted image')
        tool=read_json(tool_path);require(tool['contract_id']==case['contract_id'],'E_INCOMPATIBLE','Human interface differs')
        record.update(source_archive_sha256=sha256(source),tool_record_sha256=sha256(tool_path),sif_sha256=sha256(sif),image_id=doc['image_id'],status='running')
        job_root=output/'runtime-jobs';os.environ['BIOPACK_JOB_ROOT']=str(job_root)
        with process.runtime_session():
            images=json.loads(process.check_output(['docker','image','inspect',case['base_image_id'],doc['image_id']],text=True,timeout=60))
            base_layers=images[0]['RootFS']['Layers'];require(images[1]['RootFS']['Layers'][:len(base_layers)]==base_layers,'E_BASE','Human image did not use the common measured base layers')
            record['software_versions']=[]
            for check in case['version_checks']:
                cmd=['docker','run','--rm','--network','none','--read-only','--tmpfs','/tmp:rw,size=64m','-e','HOME=/tmp','--user','65532:65532',
                     '--cap-drop','ALL','--security-opt','no-new-privileges','--entrypoint',check['argv'][0],doc['image_id'],*check['argv'][1:]]
                p=process.run(cmd,capture_output=True,text=True,timeout=60)
                record['software_versions'].append(dict(expected=check['expected'],actual=p.stdout.strip(),returncode=p.returncode,stderr=p.stderr))
                require(p.returncode==0 and p.stdout.strip()==check['expected'],'E_VERSION','Original method version differs')
            for backend in ('docker','singularity'):
                for i,request in enumerate(case['requests']):
                    dest=output/backend/str(i);row=dict(runtime=backend,request=request,request_sha256=sha256(request),output=str(dest),status='not_run')
                    record['runs'].append(row);write_json(output/'report.json',record)
                    try:
                        verify_files(lock['files']);record['attempted_analysis_calls']+=1
                        result=run_with_receipt(run,job_root,tool['tool_id'],request,dest,backend,image=doc['image_id'] if backend=='docker' else str(sif),
                                                tool_record=tool,runtime_helper=lock['singularity_helper'] if backend=='singularity' else None)
                        require(result['status']=='passed','E_EXECUTION',str(result.get('errors',[])))
                        record['completed_container_analyses']+=1
                        req=read_json(request);_,data=validate_inputs(req,Path(request).parent);validate_output(req,data,result['outputs']['core'],dest);del data
                        reference=case['references'][i]
                        if case['comparator']['kind']=='native_bulk':comparison=native_bulk(dest,reference['path'],case['comparator']['columns'])
                        else:
                            module,name=case['comparator']['entrypoint'].split(':');comparison=getattr(importlib.import_module(module),name)(dest,reference['path'])
                        row.update(status='passed',comparison=comparison,result_sha256=sha256(dest/'result.json'),reference_files=reference['files'])
                    except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_JUDGE'),error=str(exc))
                    write_json(output/'report.json',record)
        # Both formats must execute the same adapter source, as observed in the
        # standard runtime provenance. This is not an adversarial attestation.
        if len(record['runs'])==4 and all(r['status']=='passed' for r in record['runs']):
            adapter_hashes={read_json(Path(r['output'])/'provenance.json')['adapter_sha256'] for r in record['runs']}
            require(len(adapter_hashes)==1,'E_IMAGE','Docker/SIF adapter source hashes differ')
            record.update(status='passed',adapter_sha256=adapter_hashes.pop())
        else:record['status']='failed'
        verify_files(lock['files'])
    except Exception as exc:record.update(status='blocked' if record['attempted_analysis_calls']==0 else 'failed',code=getattr(exc,'code','E_JUDGE'),error=str(exc))
    record['external_judging_seconds']=time.monotonic()-start
    record['timing_policy']='External judge time is separate from actual human activity; no generated or retrospective human durations'
    write_json(output/'report.json',record);return record


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--lock',required=True);p.add_argument('--case',required=True)
    p.add_argument('--submission',required=True);p.add_argument('--journal',required=True);p.add_argument('--output',required=True)
    a=p.parse_args();print(judge(a.lock,a.case,a.submission,a.journal,a.output)['status'])
