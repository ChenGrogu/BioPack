"""GPU environment planning and execution evidence, separate from scientific tests."""
import json
import time
from pathlib import Path
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from .oci import write_json


def cuda_requirements(packages,cuda_tag='cu121'):
    """Pin wheel local versions so an already-installed CPU build cannot satisfy them."""
    import re
    if not re.fullmatch(r'cu[0-9]+',cuda_tag):raise ValueError('Invalid CUDA wheel tag')
    pinned=[]
    for name,version in packages.items():
        if not re.fullmatch(r'[A-Za-z0-9_.-]+',name) or not re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,3}',version):
            raise ValueError('Expected exact public release versions for CUDA wheels')
        pinned.append(f'{name}=={version}+{cuda_tag}')
    return pinned


def runtime_flags():
    from biopack import process
    mode=process.settings().get('docker_gpu_transport','gpus')
    if mode=='gpus':return ['--gpus','all']
    if mode=='nvidia_runtime':
        return ['--runtime','nvidia','--env','NVIDIA_VISIBLE_DEVICES=all',
                '--env','NVIDIA_DRIVER_CAPABILITIES=compute,utility']
    raise ValueError('Unknown Docker GPU transport; expected gpus or nvidia_runtime')


PROBE = r'''
import json,torch
if torch.version.cuda is None:raise RuntimeError('This PyTorch build has no CUDA support')
if not torch.cuda.is_available():raise RuntimeError('CUDA device is not available')
x=torch.arange(64,dtype=torch.float32,device='cuda').reshape(8,8)
y=x@torch.eye(8,device='cuda')
torch.cuda.synchronize()
if not torch.equal(x,y):raise RuntimeError('GPU operation produced an unexpected result')
print(json.dumps({'torch':torch.__version__,'cuda':torch.version.cuda,
 'device':torch.cuda.get_device_name(0),'capability':list(torch.cuda.get_device_capability(0)),
 'memory_bytes':torch.cuda.get_device_properties(0).total_memory,
 'test':'native CUDA tensor multiplication; not scientific workflow validation'}))
'''


def verify_cuda_package(image,output):
    from .install import run_command
    output=Path(output)
    code='import torch,json; assert torch.version.cuda is not None, "CPU-only PyTorch cannot be registered as a CUDA image"; print(json.dumps({"torch":torch.__version__,"cuda":torch.version.cuda,"gpu_execution":"not_run"}))'
    run_command(['docker','run','--rm','--network','none','--read-only','--tmpfs','/tmp:size=512m',
        '--entrypoint','python',image,'-c',code],output/'cuda-package.log',{},separate_stderr=True)
    return json.loads(next(line for line in reversed((output/'cuda-package.log').read_text(encoding='utf8').splitlines()) if line.startswith('{')))


def probe_image(image,output):
    from .install import run_command
    output=Path(output);result={'status':'running','started':time.time(),'image':image,'scientific_analysis':'not_run'}
    try:
        run_command(['docker','run','--rm',*runtime_flags(),'--network','none','--read-only',
            '--cap-drop','ALL','--security-opt','no-new-privileges','--memory','4g','--cpus','2',
            '--tmpfs','/tmp:rw,nosuid,size=512m','--entrypoint','python',image,'-c',PROBE],
            output/'gpu-probe.log',{},separate_stderr=True)
        lines=(output/'gpu-probe.log').read_text(encoding='utf8',errors='replace').splitlines()
        result.update(status='passed',details=json.loads(next(line for line in reversed(lines) if line.startswith('{'))))
    except Exception as exc:result.update(status='failed',reason=str(exc))
    result.update(finished=time.time(),seconds=time.time()-result['started'])
    write_json(output/'gpu-result.json',result);return result


def candidates(root,software):
    """Include known torch distributions and foundation-model entries; unknown code stays unresolved."""
    root=Path(root);selected=[]
    # The named packages directly belong to PyTorch's ecosystem. Inventory evidence
    # additionally discovers indirect dependencies after each completed install.
    ecosystem={'torch','torchvision','torchaudio','torchtext','pytorch-lightning','lightning','torch-geometric','scvi-tools'}
    for item in software:
        evidence=[]
        source=item['source'];details=source.get('metadata_details') or {}
        declared=source.get('requirements') or details.get('parsed_requirements') or []
        for text in declared:
            try:name=canonicalize_name(Requirement(text).name)
            except (ValueError,TypeError):continue
            if name in ecosystem:evidence.append({'kind':'declared_dependency','requirement':text})
        # Discovery must retain candidates even when another Poetry declaration is
        # conditional. This evidence does not make the source eligible for a base:
        # families.select still requires the complete, resolved requirement list.
        for name,declaration in (details.get('unresolved_dependency_declarations') or {}).items():
            if canonicalize_name(name) in ecosystem:
                evidence.append({'kind':'unresolved_dependency','package':name,'declaration':declaration,
                    'verification':'Resolve the condition/source before selecting a compatible GPU environment'})
        if any(m.get('category')=='细胞基础模型' for m in item['methods']):evidence.append({'kind':'foundation_model_catalogue','verification':'framework and GPU requirements still require method-specific checks'})
        for path in (root/'installations').glob(item['software_id']+'/*/software-inventory.json'):
            inventory=json.loads(path.read_text(encoding='utf8'))
            if any(canonicalize_name(p.get('name',''))=='torch' for p in inventory.get('packages',[]) if isinstance(p,dict)):
                evidence.append({'kind':'installed_dependency','path':str(path)});break
        if evidence:selected.append({**item,'gpu_selection_evidence':evidence})
    return selected


def plan(root):
    from .install import plan as installation_plan,selected_sources
    from . import scope
    root=Path(root);all_plan=installation_plan(root);spec=scope.load(root)
    chosen=candidates(root,all_plan['software'])
    if spec:
        detected={s['software_id']:s for s in chosen}
        chosen=scope.select(all_plan['software'],spec,'gpu',complete=True)
        for item in chosen:
            item['gpu_selection_evidence']=detected.get(item['software_id'],{}).get(
                'gpu_selection_evidence',[{'kind':'explicit_gpu_target'}])
    selected_ids={m['method_id'] for s in chosen for m in s['methods']}
    catalogue=json.loads((root/'catalogue.json').read_text(encoding='utf8'))['methods']
    sources=selected_sources(root)
    unresolved=[]
    for method in catalogue:
        if spec and method['method_id'] not in selected_ids:continue
        if method.get('category')=='细胞基础模型' and method['method_id'] not in selected_ids:
            source=sources.get(method['method_id'],{})
            unresolved.append({'method_id':method['method_id'],'method':method['method_name'],
                'status':source.get('status','source_discovery_needed'),'reason':source.get('reason'),
                'required_variant':'GPU','assets':'separate'})
    result={'created':time.time(),'software_candidates':chosen,'unresolved_foundation_models':unresolved,
        'policy':'GPU variants for all foundation models and detected direct/indirect PyTorch dependencies; software versions remain pinned; weights stay separate',
        'coverage':'Dependency discovery is ongoing; this is not the final count of all PyTorch methods.'}
    if spec:
        result.update(build_scope=scope.summary(spec),policy='Selected GPU variants only. Weights remain separate.')
    write_json(root/'gpu-plans'/f'{time.time_ns()}.json',result);write_json(root/('selected-gpu-plan.json' if spec else 'gpu-plan.json'),result)
    return result


def batch(root,bases,retry=False,retry_changed_base=False):
    from .scope import remaining
    from .install import install_one,python_series
    from .families import select
    import os
    root=Path(root);todo=plan(root)
    queue={'status':'running','started':time.time(),'worker_pid':os.getpid(),'kind':'gpu','completed_attempts':[],'deferred':[]}
    path=root/'queues'/f'gpu-{time.time_ns()}.json';write_json(path,queue)
    for software in remaining(root,todo['software_candidates'],'gpu'):
        if (root/'STOP').exists():queue['status']='stopped_after_current_attempt';break
        deferred=bases.get('deferred_software',{}).get(software['software_id'])
        if deferred:
            queue['deferred'].append({'software_id':software['software_id'],'reason':deferred})
            write_json(path,queue);continue
        try:
            series=python_series(software['source'].get('requires_python'))
            # Empty fallbacks ensure CPU-only bases cannot fulfil GPU variants.
            config={**bases,series:''}
            base=select(software['source'],series,config)
            if not base:raise ValueError('No compatible GPU base prepared for this software version')
            variant=bases['variant_by_image'][base]
            decision=None
            if retry_changed_base:
                from .retry_policy import changed_base
                decision=changed_base(root,software['software_id'],base,variant)
            if decision:
                queue.setdefault('retry_decisions',[]).append({'software_id':software['software_id'],**decision});write_json(path,queue)
            result=install_one(root,software,base,retry=retry or bool(decision),variant=variant,gpu=True)
            queue['completed_attempts'].append({'attempt':result['attempt'],'status':result['status'],'gpu_execution':result['gpu_execution']})
            print(json.dumps({'methods':[m['name'] for m in software['methods']],'variant':variant,'status':result['status'],'gpu_execution':result['gpu_execution']}),flush=True)
        except (ValueError,KeyError) as exc:queue['deferred'].append({'software_id':software['software_id'],'reason':str(exc)})
        except Exception as exc:
            # A claimed environment or one failed coordinator operation must
            # not discard the remaining independent GPU candidates. Keep the
            # failure explicit; this is neither a retry nor a successful build.
            queue['completed_attempts'].append({'software_id':software['software_id'],
                'status':'coordinator_failed','reason':f'{type(exc).__name__}: {exc}'})
        write_json(path,queue)
    if queue['status']=='running':queue['status']='eligible_queue_finished'
    queue['finished']=time.time();write_json(path,queue)
