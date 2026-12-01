"""Exercise the literal arena requests with the repaired method; no new dataset claims."""
import copy
import os
from pathlib import Path
import shutil
import sys

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'.development/gpb-0.8.4rc3'
sys.path.insert(0,str(SOURCE));os.environ['BIOPACK_ROOT']=str(SOURCE)
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.execution import run
from evaluation.experiment_judge import native_bulk
from evaluation.experiment_storage import run_with_receipt


def main():
    out=ROOT/'artifacts/gpb-next-stage-20261129/glmgampoi-exact-arena-01';out.mkdir(exist_ok=False)
    delivery=Path('D:/BioPack/gpb-next-stage-20261129/glmgampoi-dtype-recovery-03');bundle=read_json(delivery/'bundle.json')
    old_path=ROOT/'artifacts/training-recovery-20261127/recovered-arena-summary-01/acceptance.json'
    history=read_json(old_path)
    lock=read_json(ROOT/'artifacts/gpb-prospective-20261129/selection-01/lock.json')
    case=next(c for c in lock['cases'] if c['id']=='glmgampoi')
    record=dict(status='running',bundle_sha256=sha256(delivery/'bundle.json'),historical_acceptance_sha256=sha256(old_path),
        runs=[],requests=[],automatic_success=False,new_biological_datasets=0,
        purpose='Additional verification of byte-identical arena requests; biological data already used in recovery',driver_sha256=sha256(__file__))
    save=lambda:write_json(out/'report.json',record);save()
    try:
        for i,old in enumerate(case['requests']):
            original=Path('D:/BioPack/formal-study-20261125/human-casepacks-01/limma_voom/data')/str(i+1)/'request.json'
            req=read_json(original);qualification=read_json(old)
            a=copy.deepcopy(req);b=copy.deepcopy(qualification)
            for d in (a,b):
                for item in d['inputs'].values():item.pop('path')
            require(a==b,'E_INPUT','Scientific request differs beyond path')
            prior=[r for r in history['rows'] if r['request_sha256']==sha256(original)]
            require(prior and all(r['status']==r['independent_fidelity']=='passed' for r in prior),'E_EVIDENCE','No accepted historical same-byte request')
            for r in prior:require(sha256(Path(r['result_path'])/'result.json')==r['result_sha256'],'E_CHECKSUM','Prior result changed')
            folder=out/'requests'/str(i+1);folder.mkdir(parents=True);shutil.copyfile(original,folder/'request.json')
            for role,desc in req['inputs'].items():
                dest=folder/desc['path'];dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(Path(old).parent/qualification['inputs'][role]['path'],dest)
                require(sha256(dest)==desc['sha256'],'E_CHECKSUM','Input differs')
            record['requests'].append(dict(path=str(folder/'request.json'),sha256=sha256(original),prior_methods=sorted({r['method'] for r in prior}),historical_cells=len(prior)))
        save();jobs=out/'runtime-jobs';os.environ['BIOPACK_JOB_ROOT']=str(jobs)
        with process.runtime_session():
            for runtime in ('docker','singularity'):
                for i,request in enumerate(record['requests']):
                    dest=out/runtime/str(i+1);row=dict(runtime=runtime,request_sha256=request['sha256'],status='running',output=str(dest));record['runs'].append(row);save()
                    result=run_with_receipt(run,jobs,bundle['tool']['tool_id'],request['path'],dest,runtime,
                        image=bundle['image_id'] if runtime=='docker' else str(ROOT/'artifacts/gpb-next-stage-20261129/glmgampoi-dtype-recovery-03/images/image.sif'),
                        tool_record=bundle['tool'],runtime_helper=lock['singularity_helper'] if runtime=='singularity' else None)
                    require(result['status']=='passed','E_EXECUTION',str(result.get('errors')))
                    row.update(comparison=native_bulk(dest,case['references'][i]['path'],case['comparator']['columns']),status='passed',result_sha256=sha256(dest/'result.json'));save()
        record['status']='passed_exact_request_extension'
    except Exception as exc:record.update(status='failed',code=getattr(exc,'code','E_ARENA'),error=str(exc))
    save();print(record['status'],flush=True)


if __name__=='__main__':main()
