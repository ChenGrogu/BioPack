"""Post-study development replay with current controller; never primary heldout evidence."""
"""Controlled packaging comparison harness, separate from production UI jobs.

Full: production evidence selection, grounded matching and adapter generation.
Generic: same bounded source navigation/model/build transport, free-form method
reasoning with the public interface; no internal RAG or grounded mapping engine.
Ablation: full reasoning with schema-only runtime checks. All are judged later by
the same frozen external process. No hidden references enter model feedback.
"""
import argparse
import copy
from contextlib import contextmanager
import difflib
import json
import os
from pathlib import Path
import shutil
import sys
import time
import re
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,require,sha256,contract
from biopack.study import verify_files
from biopack.packaging.schemas import CAPABILITY,GENERATION
from biopack.packaging.model import SYSTEM
from biopack.packaging.planner import select_evidence,discover,validate_evidence
from biopack.packaging.generator import make_context,verify_generation,generate,prepare_assets
from biopack.interfaces.registry import schema_value,interface_scope,validate_config
from biopack.packaging.controller import convert_sif,process as command
from biopack.execution import run
from evaluation.budget_model import ExperimentModel
from evaluation.experiment_storage import run_with_receipt
from biopack.packaging.feedback import input_descriptors

ARMS=('full','generic_agent','no_internal_semantic_checks')
API='''Create an adapter defining run(request, loaded, output), returning (core_descriptor, transformations_list).
loaded maps each h5ad role to (AnnData, explicitly selected matrix); TSV roles to pandas DataFrames, except reference_chromosome_sizes maps to {'path': Path, 'sizes': chromosome-to-length mapping}. BAM roles map to {'path': Path} (full checks may also attach header metadata). Use this common portable subset.
Do not depend on undocumented extra entries in loaded. Output is a pathlib.Path. Use the public output schema exactly. The core_descriptor contains path (a filename relative to the output directory), format, semantic_type and whole-file sha256; never return an absolute container path.
Call the original implementation. Do not reimplement algorithms, fake counts, fit on evaluation labels, or invent assets.
Use the frozen public request, including execution seed and CPUs. No new required arguments or runtime internet.
Source code is copied to /opt/biopack/sources/<source_id>; supporting files to /opt/biopack/helpers.
Supporting_files paths must start helpers/ and end .py/.R/.sh/.json. Model credentials and host files are unavailable.
Install exact compatible dependencies in the build container. Use pip_requirements for PyPI pins and install_commands argv for original R/source installs.
The shared base inventory is provided; do not assume another method-specific environment. Preserve normalization and IDs.
You may include your own input/output checks. Data files, hidden labels and original reference results are not provided to code generation.
All generated code executes only in the container. Tools are disabled in the model process.'''


def public_interface(cid):
    spec=contract(cid)
    return dict(spec=spec,schemas={k:schema_value(spec[k]) for k in ('input_schema','parameter_schema','output_schema')},
        shared_data_schemas={p.name:read_json(p) for p in (ROOT/'data_types').glob('*.schema.json')},
        output_semantics=(ROOT/'docs/output-semantics.md').read_text(encoding='utf8'),
        execution_protocol=read_json(ROOT/'task_specs/protocol.schema.json'))


def generic_sources(report):
    # Same model-selected source files as available to other arms. No lexical RAG,
    # relation index or method-specific templates. Truncation is explicit.
    result=[];remaining=90000
    for s in report['sources']:
        for e in s.get('evidence',[]):
            text=e['text'][:max(0,remaining)];remaining-=len(text)
            result.append(dict(source_id=s['source_id'],commit=s.get('commit'),file=e['file'],text=text,truncated=len(text)<len(e['text'])))
    return result


def generic_plan(model,report,case):
    cap=model.ask('generic_plan',dict(instruction='Find the actual entrypoint and required environment/assets for the requested main workflow. Use literal evidence. The public interface is fixed. Return one capability, with unmatched status and reason if infeasible. Do not implement a different algorithm.',
        goal=case['goal'],target=case['target'],public_interface=public_interface(case['contract_id']),sources=generic_sources(report)),CAPABILITY)
    require(cap['contract_id']==case['contract_id'],'E_INCOMPATIBLE','Wrong requested interface')
    require(cap['status']=='matched','E_UNMATCHED',cap['status']+': '+cap['rationale'])
    require(re.fullmatch('[a-z][a-z0-9_]{0,79}',cap['capability_id']),'E_ID','Unsafe capability identifier')
    require(set(cap['source_ids'])<=set(s['source_id'] for s in report['sources']),'E_SOURCE','Unknown source')
    validate_evidence(cap['evidence'],report['sources'])
    return cap


def generic_generate(model,cap,report,case,feedback,previous):
    api=API+' If using biopack.common.require, its signature is require(condition, error_code, message). All three arguments are required. The controller already invokes its checks; do not guess undocumented validator function signatures inside the adapter.'
    if case['target']['python_environment']=='isolated':
        api=api.replace('/opt/biopack/','/opt/biopack-isolated/')
        api+=' This case uses an isolated Python venv. Base scientific Python packages are not active. Install compatible exact pins for this original workflow; all generated python/pip commands use that venv.'
    result=model.ask('generic_repair' if feedback else 'generic_generate',dict(instruction=api,capability=cap,
        public_interface=public_interface(case['contract_id']),sources=generic_sources(report),base_inventory=case['base_inventory'],
        feedback=feedback,previous=previous),GENERATION)
    verify_generation(result,cap);return result


def remaining(deadline,limit):
    seconds=deadline-time.monotonic();require(seconds>0,'E_EXPERIMENT_BUDGET','Whole attempt wall budget exhausted')
    return min(limit,seconds)


@contextmanager
def schema_only(enabled):
    if not enabled:yield;return
    import biopack.validation as v
    import biopack.execution as e
    from evaluation.experiment_reader import inputs,output
    saved=(v.validate_inputs,v.validate_output,e.validate_inputs,e.validate_output)
    v.validate_inputs=e.validate_inputs=inputs;v.validate_output=e.validate_output=output
    try:yield
    finally:v.validate_inputs,v.validate_output,e.validate_inputs,e.validate_output=saved


def experimental_context(ctx,tool,generated,report,base,case,arm):
    record=make_context(ctx,tool,generated,report,base,case['target'])
    if arm!='full':
        # An explicit experimental entrypoint; frozen production files are untouched.
        isolated=case['target'].get('python_environment','inherited')=='isolated'
        runtime_root='/opt/biopack-isolated' if isolated else '/opt/biopack'
        runtime_python='/opt/biopack-env/bin/python' if isolated else '/usr/local/bin/python'
        runtime_bin='/opt/biopack-env/bin/biotool' if isolated else '/usr/local/bin/biotool'
        shutil.copyfile(ROOT/'evaluation/experiment_reader.py',ctx/'experiment_reader.py')
        wrapper=f'#!{runtime_python}\nimport runpy\nrunpy.run_path("{runtime_root}/experiment_reader.py",run_name="__main__")\n'
        (ctx/'experiment-biotool').write_bytes(wrapper.encode('utf8'))
        # Native SIF invokes `biotool` explicitly, not OCI ENTRYPOINT. Install the
        # same experimental entrypoint for both transports, without editing rules.
        install=f"from pathlib import Path; import shutil; p=Path({runtime_bin!r}); shutil.copyfile({(runtime_root+'/experiment-biotool')!r},p); p.chmod(0o755)"
        docker=ctx/'Dockerfile';docker.write_text(docker.read_text(encoding='utf8')+'\nUSER 0\nRUN '+json.dumps(['python','-c',install])+'\nUSER 65532:65532\nENTRYPOINT ["biotool"]\n',encoding='utf8')
        write_json(ctx/'experimental-check-policy.json',dict(arm=arm,scientific_content_checks=False,transport_checks=True,external_judge='unchanged; separate process'))
        write_json(ctx/'context-manifest.json',{'files':[{'path':p.relative_to(ctx).as_posix(),'sha256':sha256(p)} for p in sorted(ctx.rglob('*')) if p.is_file() and p.name!='context-manifest.json']})
    return record


def case_settings(case, output):
    """Explicit development options; old locks keep their original defaults."""
    config=case.get('interface_config',{'version':'1.0.0','mode':'defaults','contracts':[]})
    config=validate_config(config)
    preferred=config.get('preferred_contracts',[])
    require(not preferred or case['contract_id'] in preferred,'E_EXPERIMENT','Requested interface is missing from the candidate scope')
    job_root=Path(case.get('runtime_job_root',Path(output)/'runtime-jobs'))
    require(job_root.is_absolute(),'E_EXPERIMENT','Runtime job root must be an explicit absolute path')
    return config,job_root


def worker(lock_path,case_id,arm,output):
    lock_path=Path(lock_path);out=Path(output);lock=read_json(lock_path);verify_files(lock['files']);require(arm in ARMS,'E_EXPERIMENT','Unknown arm')
    case=next(c for c in lock['cases'] if c['id']==case_id);out.mkdir(exist_ok=False)
    interface_config,job_root=case_settings(case,out.resolve())
    os.environ['BIOPACK_JOB_ROOT']=str(job_root)
    os.environ['BIOPACK_BUNDLE_REGISTRY']=str(out/'empty-operator-registry.json')
    os.environ['BIOPACK_ENVIRONMENT_REGISTRY']=str(out/'empty-environment-registry.json')
    write_json(out/'empty-operator-registry.json',{'tools':[]})
    write_json(out/'empty-environment-registry.json',{'images':[]})
    limits=lock['budgets'];start=time.monotonic();deadline=start+limits['max_wall_seconds'];rows=[]
    state=dict(status='running',case=case_id,arm=arm,lock_sha256=sha256(lock_path),attempts=rows,human_interventions=[],
        fidelity='not_run',actual_provider_model=None,monetary_cost=None,scope='Controlled packaging harness, not an unrestricted general-agent product benchmark',
        interface_config=interface_config,runtime_job_root=str(job_root))
    write_json(out/'state.json',state)
    model=ExperimentModel({**lock['model'],**{k:limits[k] for k in ('max_calls','max_total_input_tokens','max_total_output_tokens','max_wall_seconds')}},out/'model')
    try:
        native_inventory=None
        if case.get('native_python_executable'):
            from biopack.packaging.native_python import probe
            native_inventory=probe(case['base_image_id'],case['native_python_executable'])
            write_json(out/'native-python-inventory.json',native_inventory)
        report=copy.deepcopy(read_json(case['source_report']));report=select_evidence(model,report,case['goal']);write_json(out/'selected-sources.json',report)
        with interface_scope(interface_config):
            if arm=='generic_agent':cap=generic_plan(model,report,case)
            else:
                discovery_target={**case['target']}
                if native_inventory:
                    from biopack.packaging.native_python import public_context
                    discovery_target['packaging_context']=public_context(case['goal'],case['target'],native_inventory)
                classification=discover(model,report,case['goal'],discovery_target);write_json(out/'classification.json',classification)
                caps=[c for c in classification['capabilities'] if c['status']=='matched' and c['contract_id']==case['contract_id']]
                require(len(caps)==1,'E_UNMATCHED','Expected exactly one compatible main workflow; other capabilities remain separate evidence')
                cap=caps[0]
            from biopack.packaging.native_python import public_context,bind
            cap['packaging_context']=public_context(case['goal'],case['target'],native_inventory)
            if native_inventory:cap['native_python_binding']=bind(cap,native_inventory)
            cap['python_environment']=case['target']['python_environment'];write_json(out/'capability.json',cap);prepare_assets(cap,out/'assets')
            previous=None;feedback=None
            with process.runtime_session():
                base=case['base_image_id'];info=json.loads(process.check_output(['docker','image','inspect',base],text=True,timeout=remaining(deadline,45)))[0]
                require(info['Id']==base,'E_IMAGE','Base identity changed');tag='biopack/experiment-base:'+base.split(':')[-1][:16]
                process.run(['docker','tag',base,tag],check=True,timeout=remaining(deadline,45))
                for number in range(limits['max_repairs']+1):
                    verify_files(lock['files']);remaining(deadline,1);folder=out/f'repair-{number:02d}';folder.mkdir()
                    row=dict(index=number,status='running',stage='generation',tests=[]);rows.append(row);write_json(out/'state.json',state)
                    try:
                        result=generic_generate(model,cap,report,case,feedback,previous) if arm=='generic_agent' else generate(model,cap,report,feedback,previous)
                        write_json(folder/'generation.json',result)
                        if previous is not None:
                            (folder/'repair.patch').write_text(''.join(difflib.unified_diff(json.dumps(previous,indent=2).splitlines(True),json.dumps(result,indent=2).splitlines(True),fromfile='previous',tofile='current')),encoding='utf8')
                        previous=result;ctx=folder/'context';tool=experimental_context(ctx,cap,result,report,tag,case,arm)
                        image_tag='biopack/experiment-'+case_id+':'+arm.replace('_','-')+'-'+out.name+'-'+str(number)
                        row['stage']='build';write_json(out/'state.json',state)
                        row['build']=command(['docker','build','--progress','plain','-t',image_tag,str(ctx)],folder/'build.log',remaining(deadline,limits['build_timeout_seconds']))
                        require(row['build']['returncode']==0,'E_BUILD','See build.log')
                        image=json.loads(process.check_output(['docker','image','inspect',image_tag],text=True,timeout=remaining(deadline,45)))[0]
                        tool['image']=image['Id'];write_json(folder/'tool.json',tool);row.update(image_id=image['Id'],image_size_bytes=image['Size'],stage='analysis')
                        write_json(out/'state.json',state)
                        with schema_only(arm!='full'):
                            for i,request in enumerate(case['requests']):
                                # Request bytes cannot change to fit remaining budget. The external
                                # supervisor terminates the attempt if a whole-stage limit is reached.
                                remaining(deadline,1);test=run_with_receipt(run,job_root,tool['tool_id'],request,folder/f'docker-{i}','docker',image=image['Id'],tool_record=tool,asset_root=out/'assets')
                                row['tests'].append(dict(request=request,request_sha256=sha256(request),status=test['status'],errors=test.get('errors',[]),output=str(folder/f'docker-{i}')))
                                write_json(out/'state.json',state)
                        require(all(x['status']=='passed' for x in row['tests']),'E_ANALYSIS','At least one real-input execution/internal check failed')
                        row.update(status='passed',stage='internal_tests_complete');state.update(status='internal_tests_passed',tool=str(folder/'tool.json'),image_id=image['Id'],winning_attempt=number)
                        write_json(out/'state.json',state);break
                    except Exception as exc:
                        row.update(status='failed',code=getattr(exc,'code','E_EXPERIMENT'),error=str(exc))
                        logs=[]
                        for p in [folder/'build.log',*folder.glob('docker-*/logs/*.log')]:
                            if p.is_file():logs.append(p.read_text(encoding='utf8',errors='replace')[-12000:])
                        feedback=dict(stage=row['stage'],code=row['code'],error=row['error'],tests=row['tests'],input_descriptors=input_descriptors(case['requests']),logs='\n'.join(logs)[-22000:]);write_json(folder/'feedback.json',feedback)
                        write_json(out/'state.json',state)
                        if row['code'] in ('E_MODEL_BUDGET','E_MODEL_USAGE_UNKNOWN','E_MODEL_UNAVAILABLE','E_EXPERIMENT_BUDGET'):raise
                if state['status']=='internal_tests_passed':
                    state['stage']='sif_delivery';write_json(out/'state.json',state)
                    receipt=convert_sif(state['image_id'],out/'images',dict(sif_builder_image=lock['sif_builder_image'],build_timeout_seconds=int(remaining(deadline,limits['build_timeout_seconds'])),sif_tmpfs_mb=4096))
                    state['artifacts']=receipt;require(receipt['sif']['status']=='passed','E_SIF','Native SIF conversion failed')
                    # The same request and generated method are actually run in SIF.
                    tool=read_json(state['tool']);sif_tests=[]
                    with schema_only(arm!='full'):
                        for i,request in enumerate(case['requests']):
                            remaining(deadline,1);r=run_with_receipt(run,job_root,tool['tool_id'],request,out/f'sif-{i}','singularity',image=str(out/'images/image.sif'),tool_record=tool,asset_root=out/'assets',runtime_helper=lock['singularity_helper'])
                            sif_tests.append(dict(request_sha256=sha256(request),status=r['status'],errors=r.get('errors',[]),output=str(out/f'sif-{i}')))
                    state['sif_tests']=sif_tests;state['status']='delivered_pending_external_judge' if all(x['status']=='passed' for x in sif_tests) else 'failed'
                elif state['status']=='running':state['status']='failed'
    except Exception as exc:state.update(status='failed',code=getattr(exc,'code','E_EXPERIMENT'),error=str(exc))
    finally:
        state.update(elapsed_seconds=time.monotonic()-start,model_observed=model.record());write_json(out/'state.json',state)
    return state


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--lock',required=True);p.add_argument('--case',required=True);p.add_argument('--arm',choices=ARMS,required=True);p.add_argument('--output',required=True);a=p.parse_args()
    print(json.dumps(worker(a.lock,a.case,a.arm,a.output),ensure_ascii=False,indent=2),flush=True)
