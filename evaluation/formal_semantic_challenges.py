"""Prospectively locked on/off file-semantic checks with an unchanged external label.

The off arm retains the public JSON schemas. It does not modify production
validators or execute an algorithm. Results concern input checks only.
"""
import argparse
import os
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require,contract
from biopack.validation import schema_validate,validate_inputs
from biopack.study import verify_files

STUDY=Path('D:/BioPack/formal-study-20261125');DATA=STUDY/'semantic-inputs-01'
SOURCES={
 'rna':STUDY/'annotation-data-02/method-inputs/muraro_all_donors/request.json',
 'bulk':STUDY/'bulk-data-05/bottomly_21_mice/request.json',
 'atac':STUDY/'multiome-data-02/10k_PBMC_Multiome_nextgem_Chromium_X/atac_request.json',
 'paired':STUDY/'multiome-requests-01/10k_PBMC_Multiome_nextgem_Chromium_X.json',
 'spatial':STUDY/'spatial-data-01/visium_mop/request.json'}
CASES=[
 ('scale','fractional_counts','bulk','matrix','E_SCALE'),
 ('scale','negative_expression','rna','query','E_SCALE'),
 ('scale','normalization_provenance','rna','query','E_SEMANTICS'),
 ('modality','modality','rna','query','E_SEMANTICS'),
 ('modality','predicted_accessibility','atac','matrix','E_SEMANTICS'),
 ('modality','gene_activity_as_rna','paired','rna','E_SEMANTICS'),
 ('identity_coordinates','duplicate_object','rna','query','E_ID'),
 ('identity_coordinates','negative_region_start','atac','matrix','E_COORDINATES'),
 ('identity_coordinates','sample_conflict','paired','pairs','E_PAIRING'),
 ('replication_design','repeated_subject','bulk','matrix','E_ID'),
 ('replication_design','confounded_batch','bulk','matrix','E_DESIGN'),
 ('replication_design','contrast_unobserved','bulk','matrix','E_CONTRAST'),
 ('pairing','duplicate_pair','paired','pairs','E_ID'),
 ('pairing','missing_pair','paired','pairs','E_PAIRING'),
 ('pairing','source_pair_conflict','paired','pairs','E_PAIRING'),
 ('assets_versions','asset_checksum','spatial','training_features','E_CHECKSUM'),
 ('assets_versions','missing_training_gene','spatial','training_features','E_FEATURES'),
 ('assets_versions','reference_version','rna','reference','E_SEMANTICS')]


def prepare():
    DATA.mkdir(exist_ok=False);cases=[]
    for family,mutation,source,role,code in CASES:
        req=read_json(SOURCES[source]);folder=DATA/mutation
        for d in req['inputs'].values():
            original=(SOURCES[source].parent/d['path']).resolve()
            require(original.is_relative_to(STUDY),'E_PATH','Keep source data inside this study')
            d['path']=os.path.relpath(original,folder).replace('\\','/')
        cases.append(dict(id=mutation,family=family,mutation=mutation,role=role,expected_error_code=code,
            request=req,source_request=str(SOURCES[source]),source_request_sha256=sha256(SOURCES[source])))
    write_json(DATA/'plan.json',dict(cases=cases,source_data_not_subsampled=True,
        mutation_scope='Exactly one declared scientific fault; new physical file/checksum is transport bookkeeping',
        label_provenance='Prospective developer-defined rule violations; independent curator review pending',
        independent_biological_sample_increment=0))
    image='sha256:343616402dbae982c6cae5c3dee3d0e669d97324af77426f95a0c7fde3ad900d'
    cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges','--cpus','2','--memory','4096m',
         '--tmpfs','/tmp:rw,size=64m','--mount',f'type=bind,source={STUDY},target=/data,readonly',
         '--mount',f'type=bind,source={DATA},target=/data/semantic-inputs-01',
         '--mount',f'type=bind,source={ROOT}/evaluation/semantic_mutations.py,target=/prepare.py,readonly',
         '--entrypoint','python',image,'/prepare.py','/data/semantic-inputs-01/plan.json']
    start=time.monotonic()
    with process.runtime_session(),(DATA/'preparation.log').open('w',encoding='utf8') as log:
        p=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=3600)
    write_json(DATA/'run.json',dict(command=cmd,returncode=p.returncode,elapsed_seconds=time.monotonic()-start,script_sha256=sha256(ROOT/'evaluation/semantic_mutations.py')))
    require(p.returncode==0,'E_PREPARATION','Diagnostic preparation failed; see log')


def freeze():
    require(read_json(DATA/'preparation.json')['status']=='passed','E_PREPARATION','Complete fixture preparation first')
    out=STUDY/'semantic-selection-01';out.mkdir(exist_ok=False);plan=read_json(DATA/'plan.json');files={}
    for directory in ('biopack','task_specs','data_types','extensions','taxonomy'):
        for p in (ROOT/directory).rglob('*'):
            if p.is_file() and p.suffix in ('.json','.yaml','.yml','.py','.R') and '__pycache__' not in p.parts:files[str(p)]=sha256(p)
    for p in (Path(__file__),ROOT/'evaluation/semantic_mutations.py',DATA/'plan.json',DATA/'preparation.json'):files[str(p)]=sha256(p)
    for c in plan['cases']:
        for validity in ('valid','invalid'):
            p=DATA/c['id']/(validity+'.json');files[str(p)]=sha256(p)
            for d in read_json(p)['inputs'].values():
                f=(p.parent/d['path']).resolve();files[str(f)]=sha256(f)
    write_json(out/'lock.json',dict(stage='prospective_component_input_diagnostic',cases=plan['cases'],files=files,
        planned=72,pairs=18,arms=['json_schema_and_file_semantics','json_schema_only'],
        expected_for_both_arms={'valid':'accepted','invalid':'rejected'},
        crashes_are_rejections=False,primary_rejection_requires_expected_code=True,
        human_review='pending',scope='Existing frozen components; not generated heldout packages, scientific performance, or a complete no-checks packaging ablation'))
    print('frozen',sha256(out/'lock.json'),flush=True)


def run(attempt):
    source=STUDY/'semantic-selection-01/lock.json';lock=read_json(source);verify_files(lock['files'])
    out=STUDY/f'semantic-analysis-{attempt:02d}';out.mkdir(exist_ok=False);rows=[]
    for c in lock['cases']:
        for validity in ('valid','invalid'):
            p=DATA/c['id']/(validity+'.json');req=read_json(p)
            for arm in lock['arms']:
                start=time.monotonic();row=dict(case=c['id'],family=c['family'],validity=validity,arm=arm,request_sha256=sha256(p),observed='not_run',code=None)
                try:
                    if arm=='json_schema_and_file_semantics':
                        spec,loaded=validate_inputs(req,p.parent);del loaded
                    else:
                        spec=contract(req['contract_id']);schema_validate(req,ROOT/'task_specs/protocol.schema.json')
                        for key,field in [('inputs','input_schema'),('parameters','parameter_schema')]:schema_validate(req[key],ROOT/spec[field] if isinstance(spec[field],str) else spec[field])
                    row['observed']='accepted'
                except Exception as exc:
                    row['code']=getattr(exc,'code',None);row['error']=str(exc)
                    row['observed']='rejected' if row['code'] else 'execution_error'
                expected=lock['expected_for_both_arms'][validity]
                row.update(expected=expected,correct=row['observed']==expected and (validity=='valid' or row['code']==c['expected_error_code']),elapsed_seconds=time.monotonic()-start)
                rows.append(row);write_json(out/'report.json',dict(status='running',lock_sha256=sha256(source),planned=lock['planned'],runs=rows))
                print(c['id'],validity,arm,row['observed'],row['code'],flush=True)
    verify_files(lock['files'])
    summaries={}
    for arm in lock['arms']:
        r=[v for v in rows if v['arm']==arm]
        summaries[arm]=dict(correct=sum(x['correct'] for x in r),total=len(r),false_accepts=sum(x['validity']=='invalid' and x['observed']=='accepted' for x in r),false_rejections=sum(x['validity']=='valid' and x['observed']=='rejected' for x in r),execution_errors=sum(x['observed']=='execution_error' for x in r))
    write_json(out/'report.json',dict(status='completed',lock_sha256=sha256(source),planned=lock['planned'],runs=rows,summary=summaries,independent_human_labels='pending',biological_analysis_count=0))
    print(summaries,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','freeze','run']);p.add_argument('--attempt',type=int,default=1);a=p.parse_args()
    if a.stage=='prepare':prepare()
    elif a.stage=='freeze':freeze()
    else:run(a.attempt)
