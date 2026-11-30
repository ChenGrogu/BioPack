"""Small, frozen development arenas using the existing container runner.

No algorithm selection branches, generated code, shell arguments or result cache.
Scientific comparison is supplied by a versioned, trusted metric plugin.
"""
import copy
import datetime
import hashlib
import json
import re
import tarfile
import time
from pathlib import Path

import yaml
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, resolve, require, plugin
from biopack.execution import get_tool, run
from biopack.validation import validate_inputs, validate_output


def _id(value):
    require(isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}', value),
            'E_ARENA', 'Unsafe/empty arena item ID')
    return value


def archive_source_ids(archive):
    """Resolve config/manifest/index identities through a verified OCI graph.

    Docker classic returns the config digest; containerd may return an index.
    Only descriptors actually linking to the selected config are accepted.
    """
    with tarfile.open(archive) as stream:
        entries = json.load(stream.extractfile('manifest.json'))
        require(len(entries) == 1, 'E_IMAGE', 'Expected one OCI source image')
        raw = stream.extractfile(entries[0]['Config']).read()
        config_id = 'sha256:' + hashlib.sha256(raw).hexdigest()
        accepted = {config_id}
        if 'index.json' not in stream.getnames():
            return config_id, accepted
        def linked(descriptor, depth=0):
            digest = descriptor.get('digest', '')
            require(depth < 8 and re.fullmatch(r'sha256:[0-9a-f]{64}', digest),
                    'E_IMAGE', 'Invalid/deep OCI descriptor')
            try:
                blob = stream.extractfile('blobs/sha256/' + digest.split(':')[1]).read()
            except (KeyError, AttributeError) as exc:
                raise ValueError('OCI descriptor blob missing') from exc
            require('sha256:' + hashlib.sha256(blob).hexdigest() == digest,
                    'E_CHECKSUM', 'OCI descriptor content digest mismatch')
            node = json.loads(blob)
            if 'manifests' in node:
                # Evaluate every branch; do not skip validation after one match.
                matches = [linked(child, depth + 1) for child in node['manifests']]
                matches_config = any(matches)
            else:
                matches_config = node.get('config', {}).get('digest') == config_id
            if matches_config:
                accepted.add(digest)
            return matches_config
        for descriptor in json.load(stream.extractfile('index.json'))['manifests']:
            linked(descriptor)
        return config_id, accepted


def freeze(manifest, destination):
    manifest = Path(manifest).resolve(); destination = Path(destination).resolve()
    require(not destination.exists(), 'E_OUTPUT_EXISTS', 'Use a new lock file')
    plan = yaml.safe_load(manifest.read_text(encoding='utf-8'))
    require(set(plan) == {'arena_id','stage','contract_id','methods','datasets','runtimes','metric'},
            'E_ARENA', 'Unknown/missing arena manifest fields')
    _id(plan['arena_id'])
    require(plan['stage'] == 'development_pilot', 'E_ARENA', 'Formal studies require separate review/freeze')
    frozen = copy.deepcopy(plan); files = {}
    def pin(path):
        path = Path(path).resolve()
        require(path.is_file(), 'E_ASSET', f'Missing frozen file: {path}')
        files[str(path)] = sha256(path)
        return str(path)
    pin(manifest)
    # Freeze actual installed/check-out code and interface resources; no user state.
    for folder, patterns in [('biopack', ('*.py','*.R')), ('task_specs', ('*.json',)),
                             ('data_types', ('*.json',)), ('tools', ('*.json',)),
                             ('taxonomy', ('*.json',)), ('extensions', ('*.json',))]:
        for pattern in patterns:
            for path in sorted((ROOT/folder).rglob(pattern)): pin(path)
    for kind in ('methods','datasets','runtimes'):
        rows = frozen[kind]
        require(isinstance(rows,list) and rows, 'E_ARENA', f'{kind} cannot be empty')
        ids = [_id(row['id']) for row in rows]
        require(len(set(ids)) == len(ids), 'E_ARENA', f'Duplicate {kind} IDs')
    for method in frozen['methods']:
        require(set(method)=={'id','tool'}, 'E_ARENA','Method requires id/tool only')
        record = get_tool(method['tool'], plan['contract_id'])
        require(not record.get('bundle'), 'E_ARENA', 'Pilot supports fixed registered adapters; generated bundles need a later extension')
        require(not record.get('assets'), 'E_ARENA', 'Pilot must explicitly add asset freezing before asset-dependent methods')
        method['record'] = copy.deepcopy(record)
    for dataset in frozen['datasets']:
        require(set(dataset)=={'id','request'}, 'E_ARENA','Dataset requires id/request only')
        request_path = resolve(manifest.parent, dataset['request'])
        request = read_json(request_path)
        require(request['contract_id'] == plan['contract_id'], 'E_INCOMPATIBLE', 'Dataset interface mismatch')
        spec, _ = validate_inputs(request, request_path.parent)
        dataset.update(request=pin(request_path), request_sha256=sha256(request_path),
                       definition_status=spec['lifecycle'])
        for item in request['inputs'].values():
            pin(resolve(request_path.parent,item['path']))
            if item.get('index'): pin(resolve(request_path.parent,item['index']))
    docker_ids={r['image'] for r in frozen['runtimes'] if r['backend']=='docker'}
    for runtime in frozen['runtimes']:
        allowed={'id','backend','image'} if runtime['backend']=='docker' else {'id','backend','image','oci_archive','conversion_receipt'}
        require(set(runtime)==allowed, 'E_ARENA', 'SIF also requires its OCI archive and conversion receipt')
        require(runtime['backend'] in ('docker','singularity','apptainer'), 'E_RUNTIME', 'Container runtime required')
        if runtime['backend']=='docker':
            require(re.fullmatch(r'sha256:[0-9a-f]{64}',runtime['image']), 'E_IMAGE', 'Pin the real local Docker image ID')
        else:
            runtime['image'] = pin(resolve(manifest.parent, runtime['image']))
            archive=resolve(manifest.parent,runtime['oci_archive']); receipt=resolve(manifest.parent,runtime['conversion_receipt'])
            runtime['oci_archive']=pin(archive);runtime['conversion_receipt']=pin(receipt)
            conversion=read_json(receipt)
            require(files[runtime['image']]==conversion['sif']['sha256'] and files[str(archive)]==conversion['docker_archive']['sha256'],
                    'E_CHECKSUM','SIF/archive differs from conversion receipt')
            config_id, source_ids = archive_source_ids(archive)
            require(not docker_ids or docker_ids.issubset(source_ids),'E_IMAGE','Docker and SIF do not share the same OCI source')
            runtime['oci_source_config_digest']=config_id
            runtime['oci_source_verified_identities']=sorted(source_ids)
    require({'entrypoint','parameters'}<=set(frozen['metric'])<= {'entrypoint','parameters','assets'},
            'E_ARENA','Metric requires entrypoint/parameters and optional evaluator assets')
    if 'assets' in frozen['metric']:
        require(isinstance(frozen['metric']['assets'],dict),'E_ARENA','Evaluator assets must be a named mapping')
        input_paths={resolve(Path(ds['request']).parent,d[field]) for ds in frozen['datasets']
                     for d in read_json(ds['request'])['inputs'].values() for field in ('path','index') if d.get(field)}
        input_hashes={sha256(path) for path in input_paths}
        for name,item in frozen['metric']['assets'].items():
            _id(name)
            require(set(item)=={'path','sha256'},'E_ARENA','Evaluator asset needs path and SHA256')
            path=resolve(manifest.parent,item['path'])
            require(path not in input_paths,'E_ARENA','Evaluator-only asset must not also be a method input')
            require(path.is_file() and sha256(path)==item['sha256'],'E_CHECKSUM','Evaluator asset checksum mismatch')
            require(item['sha256'] not in input_hashes,'E_ARENA','Evaluator-only asset must not duplicate a method input')
            item['path']=pin(path)
    metric = plugin(frozen['metric']['entrypoint'])
    import inspect
    source = inspect.getsourcefile(metric)
    require(source is not None, 'E_ARENA','Metric must have inspectable source')
    pin(source)
    frozen.update(lock_version='1.0.0', frozen_at=datetime.datetime.now(datetime.timezone.utc).isoformat(), files=files,
                  scope='development pilot; no automatic-onboarding or biological accuracy claim')
    write_json(destination, frozen)
    return {'status':'passed','lock':str(destination),'sha256':sha256(destination),
            'planned_runs':len(frozen['methods'])*len(frozen['datasets'])*len(frozen['runtimes'])}


def verify(lock):
    for name, checksum in lock['files'].items():
        path = Path(name)
        require(path.is_file() and sha256(path)==checksum, 'E_ARENA_CHANGED', f'Frozen file changed: {name}')


def execute(lock_path, output):
    lock_path=Path(lock_path).resolve(); output=Path(output).resolve()
    lock=read_json(lock_path); verify(lock)
    require(not output.exists(), 'E_OUTPUT_EXISTS', 'Arena attempts are append-only; choose a new output directory')
    output.mkdir(parents=True); write_json(output/'lock.snapshot.json',lock)
    report={'arena_id':lock['arena_id'],'stage':lock['stage'],'lock_sha256':sha256(lock_path),
            'status':'not_run','runtime_probes':{},'runs':[], 'algorithm_ranking':None,
            'original_method_comparison':{'status':'not_run'},'model_calls':0,'model_cost':None}
    write_json(output/'report.json',report)
    for rt in lock['runtimes']:
        args=['docker','version','--format','{{.Server.Version}}'] if rt['backend']=='docker' else [rt['backend'],'--version']
        try:
            probe=process.run(args,capture_output=True,text=True,timeout=30)
            info={'status':'passed' if probe.returncode==0 else 'blocked',
                  'command':args,'returncode':probe.returncode,'stdout':probe.stdout,'stderr':probe.stderr,
                  'scope':'runtime availability only, not analysis'}
        except (OSError, process.TimeoutExpired) as exc:
            info={'status':'blocked','error':str(exc),'scope':'runtime availability only'}
        report['runtime_probes'][rt['id']]=info
        host_block=None
        for ds in lock['datasets']:
            for method in lock['methods']:
                verify(lock)  # Never mix changed inputs/code into an in-progress attempt.
                started=time.monotonic(); run_dir=output/'runs'/rt['id']/ds['id']/method['id']
                row={'method':method['id'],'tool':method['tool'],'dataset':ds['id'],
                     'runtime':rt['id'],'request_sha256':ds['request_sha256'],
                     'status':'not_run','execution_requested':False,'analysis_started':False,'output':str(run_dir),'metrics':None,
                     'original_method_comparison':'not_run'}
                try:
                    if host_block is not None:
                        row.update(status='blocked',failure_class='prior_host_launch_failure',error=host_block)
                    elif info['status']=='blocked':
                        row.update(status='blocked',failure_class='runtime_unavailable',error='See runtime_probes')
                    else:
                        row['execution_requested']=True
                        result=run(method['tool'],ds['request'],run_dir,rt['backend'],image=rt['image'],tool_record=method['record'])
                        row['status']=result['status']; row['errors']=result.get('errors',[])
                        row['analysis_started']=True if result['status']=='passed' else None
                        if result['status']!='passed' and any(e.get('code') in ('E_RUNTIME_HOST','E_RUNTIME_MISSING','E_IMAGE') for e in row['errors']):
                            host_block='Host launch failed earlier in this runtime; see preserved first failure'
                            row.update(status='blocked',failure_class='runtime_or_image_unavailable',analysis_started=False)
                        if result['status']=='passed':
                            require(result['tool']==method['tool'] and result['version']==method['record']['version'],
                                    'E_VERSION','Runtime method identity/version mismatch')
                            request=read_json(ds['request']); _, data=validate_inputs(request,Path(ds['request']).parent)
                            validate_output(request,data,result['outputs']['core'],run_dir)
                            extra={'assets':lock['metric']['assets']} if 'assets' in lock['metric'] else {}
                            row['metrics']=plugin(lock['metric']['entrypoint'])(request,data,result,run_dir,lock['metric']['parameters'],**extra)
                            row['result_sha256']=sha256(run_dir/'result.json')
                except Exception as exc:
                    row.update(status='failed',code=getattr(exc,'code','E_EXECUTION'),error=str(exc))
                    if row['code'] in ('E_RUNTIME_MISSING','E_RUNTIME_HOST','E_IMAGE','E_ASSET'):
                        row.update(status='blocked',failure_class='runtime_or_image_unavailable',analysis_started=False)
                        if row['code'] in ('E_RUNTIME_MISSING','E_RUNTIME_HOST','E_IMAGE'):
                            host_block='Host launch failed earlier in this runtime; see preserved first failure'
                row['elapsed_seconds']=time.monotonic()-started
                report['runs'].append(row); write_json(output/'report.json',report)
    verify(lock)
    statuses=[r['status'] for r in report['runs']]
    report['coverage']={'candidate_methods':len(lock['methods']),'planned_runs':len(statuses),
                        **{s:statuses.count(s) for s in ('passed','failed','blocked','not_run')}}
    report['status']='passed' if all(s=='passed' for s in statuses) else 'blocked' if all(s=='blocked' for s in statuses) else 'partial'
    report['scope']='Execution/interface/descriptive summaries only; independent original-method validation remains separate'
    write_json(output/'report.json',report)
    lines=['# Arena pilot', '', report['scope'], '', '| Method | Input | Runtime | Status |', '|---|---|---|---|']
    lines += [f"| {r['method']} | {r['dataset']} | {r['runtime']} | {r['status']} |" for r in report['runs']]
    lines += ['',f"Coverage: {report['coverage']}",'','No algorithm ranking or biological accuracy claim.']
    (output/'report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return report
