from biopack.packaging.feedback import input_descriptors
"""One build for compatible uses of the same source; separate per-use evidence."""
import copy
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import uuid
from packaging.requirements import Requirement
from biopack.common import BioPackError, contract, read_json, write_json, sha256, require
from biopack import process as subprocess
from biopack.interfaces.registry import active_config
from biopack.packaging.generator import make_context, generate, prepare_assets, verify_generation
from biopack.packaging.contracts import preflight, verify_plan, verify_preflight
from biopack.packaging.resources import check_build_storage


def candidates(capabilities, cross_source=False):
    """Do not merge unrelated papers or infer that version ranges are compatible."""
    if cross_source:
        from biopack.packaging.benchmark_groups import candidates as benchmark_candidates
        return benchmark_candidates(capabilities)
    groups = {}
    for cap in capabilities:
        if cap.get('status') != 'matched' or not cap.get('execution_plan'):
            continue
        environment = {k:v for k,v in cap['environment'].items() if k != 'system_notes'}
        for field in ('pip','apt','r_packages'):
            if isinstance(environment.get(field),list):environment[field]=sorted(environment[field])
        identity = {'sources': sorted(cap['source_ids']), 'environment': environment,
                    'python_environment': cap.get('python_environment','inherited')}
        key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:16]
        groups.setdefault(key, []).append(cap)
    return [(key, members) for key, members in groups.items() if len(members) > 1]


def merge_generations(capabilities, generations, cross_source=False):
    merged = copy.deepcopy(generations[capabilities[0]['capability_id']])
    pins, apt, helpers = {}, {}, {}
    commands = [] if cross_source else merged['install_commands']
    for cap in capabilities:
        item = generations[cap['capability_id']]
        verify_generation(item, cap)
        if cross_source:
            for command in item['install_commands']:
                if command not in commands:commands.append(command)
        else:
            require(item['install_commands'] == commands, 'E_SHARED_CONFLICT',
                    'Different source installation commands require separate environments')
        for raw in item['pip_requirements']:
            req = Requirement(raw); key = req.name.lower().replace('_','-')
            require(key not in pins or pins[key] == str(req), 'E_SHARED_CONFLICT',
                    'Different dependency pins or markers: '+key)
            pins[key] = str(req)
        for raw in item['apt_packages']:
            key = raw.split('=')[0]
            require(key not in apt or apt[key] == raw, 'E_SHARED_CONFLICT', 'Different system package pins: '+key)
            apt[key] = raw
        for helper in item['supporting_files']:
            key = helper['path']
            require(key not in helpers or helpers[key]['content'] == helper['content'],
                    'E_SHARED_CONFLICT', 'Supporting files conflict: '+key)
            helpers[key] = helper
    merged.update(pip_requirements=sorted(pins.values()), apt_packages=sorted(apt.values()),install_commands=commands,
                  supporting_files=list(helpers.values()))
    return merged


def make_shared_context(folder, capabilities, generations, sources, base, target):
    merged = merge_generations(capabilities, generations,target.get('benchmark_cross_source',False))
    context_capability=copy.deepcopy(capabilities[0])
    context_capability['source_ids']=sorted({s for c in capabilities for s in c['source_ids']})
    make_context(folder, context_capability, merged, sources, base, target)
    folder = Path(folder)
    template = read_json(folder/'tools/registry.json')['tools'][0]
    records = {}
    for cap in capabilities:
        key = cap['capability_id']
        require(re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_-]*',key), 'E_ADAPTER', 'Unsafe capability identifier')
        module = 'usage_' + key.replace('-','_')
        require(module not in {v['adapter'].split(':')[0] for v in records.values()}, 'E_SHARED_CONFLICT', 'Adapter module collision')
        (folder/(module+'.py')).write_text(generations[key]['adapter_python'],encoding='utf-8')
        write_json(folder/('generation_'+key+'.json'),generations[key])
        record = copy.deepcopy(template)
        record.update(tool_id=key, contract_id=cap['contract_id'], adapter=module+':run',
                      original_entrypoint=cap['entrypoint'],assets=cap['required_assets'],
                      evidence=cap['evidence'],execution_plan=cap['execution_plan'],
                      source={'source_ids':cap['source_ids'],'snapshots':[{k:s.get(k) for k in ('source_id','original','commit','snapshot_sha256')}
                          for s in sources['sources'] if s['source_id'] in cap['source_ids']]})
        records[key] = record
    write_json(folder/'tools/registry.json',{'tools':list(records.values())})
    dockerfile = (folder/'Dockerfile').read_text(encoding='utf-8')
    dockerfile = re.sub(r'^ENV BIOPACK_TOOL=.*$', 'ENV BIOPACK_TOOL=""', dockerfile, flags=re.M)
    (folder/'Dockerfile').write_text(dockerfile,encoding='utf-8')
    write_json(folder/'context-manifest.json',{'files':[{'path':p.relative_to(folder).as_posix(),'sha256':sha256(p)}
        for p in sorted(folder.rglob('*')) if p.is_file() and p.name!='context-manifest.json']})
    return records, merged


def build_group(group_id, caps, model, sources, manifest, manifest_path, folder, state, cfg, target):
    # Import only when invoked, keeping the existing single-use builder usable.
    from biopack.packaging.controller import process, convert_sif, test_requests, frozen_hash, agent_hash, event
    from biopack.packaging import environments
    from biopack.execution import run
    from biopack.packaging.dependencies import isolated_requirements, version_receipt_code
    from biopack.packaging.delivery import prepare_delivery
    from biopack.registry import register_bundle
    if group_id in state.get('shared_delivery_checkpoints',{}):
        deliver_checkpoint(group_id,folder,state,cfg);return
    target={**target,'benchmark_cross_source':bool(cfg.get('benchmark_cross_source',False))}
    group = Path(folder)/'shared-images'/group_id; group.mkdir(parents=True,exist_ok=True)
    requests, receipts, specs, generations = {}, {}, {}, {}
    feedback = {}
    for cap in caps:
        key=cap['capability_id']; method=Path(folder)/'methods'/key; method.mkdir(parents=True,exist_ok=True)
        specs[key]=contract(cap['contract_id']); write_json(method/'interface.json',specs[key])
        requests[key]=test_requests(specs[key],manifest,manifest_path,method/'validation-inputs')
        require(requests[key],'E_VALIDATION_DATA','No small data for '+key)
        verify_plan(cap['execution_plan'],sources);write_json(method/'execution-plan.json',cap['execution_plan'])
        receipts[key]=preflight(cap['execution_plan'],requests[key],method/'input-preflight.json')
        verify_preflight(receipts[key]);prepare_assets(cap,method/'assets')
        state['capabilities'][key]={'classification':'matched','status':'not_run','attempts':[],
            'fidelity':'not_run','automatic_generation':True,'shared_image_group':group_id,
            'input_preflight':{'status':'passed','report':str(method/'input-preflight.json')}}
    for attempt in range(cfg.get('max_repairs',2)+1):
        check_build_storage(folder,cfg)
        require(frozen_hash()==state['frozen_contracts_sha256'] and agent_hash()==state['agent_sha256'],
                'E_FROZEN','Source of the builder or input/output specifications changed')
        previous = copy.deepcopy(generations)
        generation_errors={}
        for cap in caps:
            key=cap['capability_id'];verify_plan(cap['execution_plan'],sources);verify_preflight(receipts[key])
            if key not in generations or key in feedback:
                guidance=feedback.get(key)
                first=caps[0]['capability_id']
                if key != first and first in generations and not target['benchmark_cross_source']:
                    common=generations[first]
                    guidance={**(guidance or {'stage':'shared_environment'}),
                              'shared_environment_instruction':'The first usage has already proposed or repaired the shared installation. Copy its requirements, commands and supporting file paths/contents EXACTLY when compatible. Do not independently produce an alternative fix for the same environment problem. Repair this usage adapter independently; if a genuinely different installation is needed, explain the conflict. Never alter either scientific algorithm.',
                              'shared_environment':{k:common[k] for k in ('pip_requirements','apt_packages','install_commands','supporting_files')}}
                try:generations[key]=generate(model,cap,sources,guidance,generations.get(key))
                except BioPackError as exc:
                    if exc.code in ('E_MODEL_UNAVAILABLE','E_MODEL_BUDGET','E_FROZEN'):raise
                    generation_errors[key]={'stage':'generation_validation','error':{'code':exc.code,'message':str(exc)}}
                    state['capabilities'][key]['attempts'].append({'attempt':attempt,'status':'failed',**generation_errors[key]})
        if generation_errors:
            feedback=generation_errors;write_json(group/f'generation-errors-{attempt}.json',generation_errors)
            write_json(Path(folder)/'state.json',state);continue
        # Conflicting generated installations must fall back before any shared build.
        merge_generations(caps,generations,target['benchmark_cross_source'])
        where=group/('attempt-'+uuid.uuid4().hex[:8]);where.mkdir()
        write_json(where/'generation.json',generations)
        if feedback:
            write_json(where/'repair-feedback.json',feedback)
            patch = ''.join(difflib.unified_diff(json.dumps(previous,indent=2,sort_keys=True).splitlines(True),
                json.dumps(generations,indent=2,sort_keys=True).splitlines(True),fromfile='previous-generation.json',tofile='generation.json'))
            (where/'repair.patch').write_text(patch,encoding='utf-8')
        base=cfg.get('base_image','biopack/core:0.1.0')
        base_info=json.loads(subprocess.check_output(['docker','image','inspect',base],text=True,timeout=30))[0]
        base_tag='biopack/frozen-base:'+base_info['Id'].split(':')[-1][:16]
        subprocess.run(['docker','tag',base_info['Id'],base_tag],check=True,timeout=30)
        tools, merged=make_shared_context(where/'context',caps,generations,sources,base_tag,target)
        tag='biopack/shared-'+group_id+':'+uuid.uuid4().hex[:12]
        built=process(['docker','build','-t',tag,str(where/'context')],where/'build.log',cfg.get('build_timeout_seconds',900))
        record={'attempt':attempt,'build':built,'context':str(where/'context'),'tests':[],
                'base_image_id':base_info['Id'],'status':'failed'}
        for cap in caps:state['capabilities'][cap['capability_id']]['attempts'].append(copy.deepcopy(record))
        write_json(Path(folder)/'state.json',state)
        if built['returncode']:
            log=(where/'build.log').read_text(encoding='utf-8',errors='replace')[-18000:]
            from biopack.packaging.runtime_diagnostics import missing_wsl_context
            context_failure=missing_wsl_context(where/'context',log)
            if context_failure:
                write_json(where/'runtime-context-diagnostic.json',context_failure)
                require(False,'E_RUNTIME_HOST','Shared build context exists on the controller but WSL could not read it; restore the mount before a new attempt. No method-code repair is attempted.')
            require(not any(x in log.lower() for x in ('input/output error','no space left on device','cannot connect to the docker daemon')),
                    'E_RUNTIME_HOST','Container host failure; inspect '+str(where/'build.log'))
            feedback={c['capability_id']:{'stage':'shared_build','log':log} for c in caps};continue
        image=json.loads(subprocess.check_output(['docker','image','inspect',tag],text=True,timeout=30))[0]
        pins=isolated_requirements(merged['pip_requirements']) if target.get('python_environment')=='isolated' else merged['pip_requirements']
        version_result=process(['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL',
            '--security-opt','no-new-privileges','--entrypoint','python',image['Id'],'-c',version_receipt_code(pins)],where/'installed-versions.json',60)
        require(version_result['returncode']==0,'E_SHARED_CONFLICT' if target['benchmark_cross_source'] else 'E_PAPER_VERSION','Shared image installed-version check failed; isolated environments required')
        feedback={}
        for cap in caps:
            key=cap['capability_id'];tools[key]['image']=image['Id']; item=state['capabilities'][key]
            results=[]
            for i,request in enumerate(requests[key]):
                dest=where/key/('test-'+str(i))
                try:
                    test=run(key,request,dest,'docker',image['Id'],tool_record=tools[key],asset_root=Path(folder)/'methods'/key/'assets')
                    results.append({'request':str(request),'request_sha256':sha256(request),'status':test['status'],
                                    'errors':test.get('errors',[]),'output':str(dest)})
                except Exception as exc:
                    if getattr(exc,'code',None)=='E_RUNTIME_HOST':raise
                    results.append({'status':'failed','errors':[{'code':getattr(exc,'code','E_TEST'),'message':str(exc)}]})
            item['attempts'][-1].update(tests=results,image_id=image['Id'],image_size_bytes=image['Size'])
            if any(r['status']!='passed' for r in results):
                logs='\n'.join(p.read_text(encoding='utf-8',errors='replace')[-8000:] for p in (where/key).glob('test-*/logs/*.log'))
                feedback[key]={'stage':'shared_execution','tests':results,'logs':logs[-16000:],'input_descriptors':input_descriptors(requests[key])}
            else:item['attempts'][-1]['status']='passed'
        write_json(Path(folder)/'state.json',state)
        if feedback:continue
        inventory=environments.probe(image['Id'])
        if target['benchmark_cross_source']:
            from biopack.packaging.benchmark_groups import check_installed
            try:requirement_check=check_installed(caps,generations,inventory)
            except Exception as exc:
                write_json(where/'shared-requirement-check.json',{'status':'failed','code':getattr(exc,'code','E_ENVIRONMENT'),'message':str(exc),'inventory':inventory})
                raise
            write_json(where/'shared-requirement-check.json',requirement_check)
        drafts={}
        for cap in caps:
            key=cap['capability_id'];tool=tools[key];module=tool['adapter'].split(':')[0]
            drafts[key]={'bundle_version':'1.0.0','tool':tool,'image_id':image['Id'],'image_tag':tag,
                'contract_id':cap['contract_id'],'contract_lifecycle':specs[key]['lifecycle'],
                'assets':cap['required_assets'],'source_evidence':cap['evidence'],
                'validation':{'interface_and_execution':'passed','request_count':len(requests[key]),
                    'request_hashes':[sha256(p) for p in requests[key]],'scientific_fidelity':'not_run',
                    'docker':'passed','apptainer':'not_run','singularity':'not_run','input_preflight':'passed',
                    'data_kind':'see_request_provenance'},
                'generation':{'provider':cfg.get('model',{}).get('provider','codex'),'model':cfg.get('model',{}).get('model'),
                    'adapter_sha256':sha256(where/'context'/(module+'.py')),'human_modifications':[]},
                'frozen_contracts_sha256':state['frozen_contracts_sha256'],'interface_configuration':active_config(),
                'execution_plan':cap['execution_plan'],'interface_sha256':specs[key].get('interface_sha256'),
                'installed_versions':read_json(where/'installed-versions.json'),'software_inventory':inventory,
                'build_target':target,'paper_version_alignment':cap.get('paper_version_alignment',[]),
                'environment_recipe_sha256':environments.recipe_identity(merged,environments.capability_sources(cap,sources))}
        checkpoint={'version':'1.0.0','group_id':group_id,'image_id':image['Id'],
                    'build_attempts':attempt+1,'bundles':drafts,
                    'context':where.name+'/context','base':base,'base_id':base_info['Id']}
        path=group/'delivery-checkpoint.json';write_json(path,checkpoint)
        state.setdefault('shared_delivery_checkpoints',{})[group_id]={'path':path.relative_to(folder).as_posix(),'sha256':sha256(path)}
        write_json(Path(folder)/'state.json',state)
        deliver_checkpoint(group_id,folder,state,cfg)
        return
    for cap in caps:state['capabilities'][cap['capability_id']].update(status='failed',reason='Shared build repair budget exhausted')
    if target['benchmark_cross_source']:
        require(False,'E_SHARED_CONFLICT','Combined benchmark environment failed validation; retain these attempts and try isolated environments')


def deliver_checkpoint(group_id,folder,state,cfg):
    """Resume only export/delivery of already-tested immutable image contents."""
    from biopack.packaging.controller import convert_sif,event
    from biopack.packaging.delivery import prepare_delivery
    from biopack.registry import register_bundle
    folder=Path(folder).resolve();ref=state['shared_delivery_checkpoints'][group_id]
    path=(folder/ref['path']).resolve()
    require(path.is_relative_to(folder) and sha256(path)==ref['sha256'],'E_FROZEN','Delivery checkpoint changed')
    checkpoint=read_json(path);group=path.parent;image_id=checkpoint['image_id']
    info=json.loads(subprocess.check_output(['docker','image','inspect',image_id],text=True,timeout=30))[0]
    require(info['Id']==image_id,'E_IMAGE','Validated image is unavailable')
    for key,bundle in checkpoint['bundles'].items():
        require(re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_-]*',key),'E_ADAPTER','Unsafe capability identifier')
        require(bundle['image_id']==image_id,'E_IMAGE','Checkpoint mixes different images')
        verify_preflight(read_json(folder/'methods'/key/'input-preflight.json'))
    artifacts=convert_sif(image_id,group,cfg) if cfg.get('export',True) else {'docker_archive':{'status':'not_run'},'sif':{'status':'not_run'}}
    from . import image_build as images
    mode=images.output_format(cfg)
    if checkpoint.get('context'):
        context=(group/checkpoint['context']).resolve()
        require(context.is_relative_to(group.resolve()),'E_FROZEN','Unexpected context path')
        artifacts.update(images.recipes(context,group,mode,checkpoint['base'],checkpoint['base_id']))
    links=[]
    for key,draft in checkpoint['bundles'].items():
        method=folder/'methods'/key;bundle=copy.deepcopy(draft);sharing={}
        for kind,artifact in artifacts.items():
            if artifact.get('path') and artifact.get('sha256'):
                src=group/artifact['path'];dst=method/artifact['path']
                if dst.exists():
                    require(sha256(dst)==artifact['sha256'],'E_CHECKSUM','Existing delivery archive changed')
                    sharing[kind]='existing_verified'
                else:
                    try:os.link(src,dst);sharing[kind]='hard_link'
                    except OSError:shutil.copyfile(src,dst);sharing[kind]='copy'
        bundle['tool']['sif']='image.sif' if artifacts['sif']['status']=='passed' else None
        bundle.update(artifacts=artifacts,image_format=mode,shared_image={'group_id':group_id,'capabilities':list(checkpoint['bundles']),
                      'artifact_storage':sharing,'build_count_this_attempt':1})
        write_json(method/'software-inventory.json',bundle['software_inventory']);write_json(method/'bundle.json',bundle)
        prepare_delivery(method/'bundle.json')
        item=state['capabilities'][key];item.pop('error',None)
        item.update(status='passed',bundle=(method/'bundle.json').relative_to(folder).as_posix(),artifacts=artifacts,
                    delivery_status='passed' if images.delivered(artifacts,mode) else 'blocked')
        if cfg.get('register',True):item['registration']=register_bundle(method/'bundle.json')
        links.append({'capability_id':key,'bundle':item['bundle'],'contract_id':bundle['contract_id']})
    receipt={'group_id':group_id,'status':'passed','image_id':image_id,'capabilities':links,
             'build_attempts':checkpoint['build_attempts'],'artifacts':artifacts,'scientific_fidelity':'not_run'}
    write_json(group/'shared-image.json',receipt)
    state['shared_images']=[r for r in state.get('shared_images',[]) if r['group_id']!=group_id]+[receipt]
    event(folder,'shared_image_delivered',group_id=group_id,image_id=image_id,capabilities=list(checkpoint['bundles']))
