from biopack.packaging.r_versions import r_versions_equal
"""Measured image software inventory and conservative cross-job environment reuse.

The index is local operator metadata, never an instruction from a paper/repository.
Matching does not execute a candidate; selection re-probes its immutable image.
"""
import copy
import hashlib
import inspect
import json
import os
from pathlib import Path
import re
import sqlite3
from biopack import process as subprocess
import time
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from biopack.common import BioPackError, read_json, require, sha256, write_json
from biopack.packaging.dependencies import isolated_requirements, python_compatible


def r_inventory_rows(text):
    """R lists installations in library search order; preserve the first match."""
    effective={};locations={};shadowed={}
    for line in (text or '').splitlines():
        fields=line.split('\t')
        if len(fields)!=3:continue
        name,version,library=fields
        if name in effective:
            shadowed.setdefault(name,[]).append({'version':version,'library':library})
        else:
            effective[name]=version;locations[name]=library
    return {'r_packages':effective,'r_package_locations':locations,'r_shadowed_packages':shadowed}


def inventory_code():
    # Read package metadata; do not import scientific packages or print environment variables.
    return inspect.getsource(r_inventory_rows) + '''\nimport importlib.metadata as m,json,platform,sys,subprocess,shutil,os
def command(args):
 try:
  p=subprocess.run(args,capture_output=True,text=True,timeout=25)
  return (p.stdout if p.returncode==0 else None)
 except (OSError,subprocess.TimeoutExpired):return None
r=command(['Rscript','--vanilla','-e','for (lib in .libPaths()) {x<-installed.packages(lib.loc=lib);write.table(x[,c("Package","Version","LibPath"),drop=FALSE],row.names=FALSE,col.names=FALSE,sep="\\t",quote=FALSE)}']) if shutil.which('Rscript') else None
dpkg=command(['dpkg-query','-W','-f=${binary:Package}\\t${Version}\\n']) if shutil.which('dpkg-query') else None
def pairs(s):return dict(line.split('\\t',1) for line in (s or '').splitlines() if '\\t' in line)
print(json.dumps({'schema_version':'1.0.0','python':platform.python_version(),'python_executable':sys.executable,'platform':{'os':platform.system().lower(),'architecture':{'x86_64':'amd64','aarch64':'arm64'}.get(platform.machine(),platform.machine())},'python_environment':'isolated' if sys.prefix!=sys.base_prefix else 'inherited','runtime_root':os.environ.get('BIOPACK_ROOT'),'python_packages':{d.metadata['Name']:d.version for d in m.distributions() if d.metadata.get('Name')},**r_inventory_rows(r),'system_packages':pairs(dpkg),'coverage':{'python':'complete_metadata','r':'measured_library_search_order' if r is not None else 'unavailable','system':'dpkg_measured' if dpkg is not None else 'unavailable'},'scope':'Installed metadata in default library search order, not proof that every package/API works or GPU is available; explicit runtime library overrides require a new probe'},sort_keys=True))
'''


def probe(image_id, timeout=90):
    require(re.fullmatch(r'sha256:[0-9a-f]{64}', image_id or ''), 'E_IMAGE', 'Immutable Docker image ID required')
    try:
        inspected = subprocess.run(['docker', 'image', 'inspect', image_id], capture_output=True, text=True, timeout=20)
        if inspected.returncode:
            detail=inspected.stderr.lower()
            host=any(x in detail for x in ('cannot connect','is the docker daemon running','pipe/docker','pipe\\docker','error during connect','read-only file system','input/output error'))
            raise BioPackError('E_RUNTIME_HOST' if host else 'E_IMAGE_UNAVAILABLE', 'Cached image probe unavailable: '+inspected.stderr[-1200:])
        info = json.loads(inspected.stdout)[0]
        require(info['Id'] == image_id, 'E_CHECKSUM', 'Docker image identity changed')
        cmd = ['docker', 'run', '--rm', '--network', 'none', '--read-only', '--user', '65532:65532',
               '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--tmpfs', '/tmp:rw,size=128m',
               '-e', 'HOME=/tmp', '--entrypoint', 'python', image_id, '-c', inventory_code()]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        require(p.returncode == 0, 'E_RUNTIME_HOST' if p.returncode == 125 else 'E_ENVIRONMENT_PROBE', 'Offline inventory probe failed: ' + p.stderr[-1800:])
        record = json.loads(p.stdout)
        require(record['platform'] == {'os': info['Os'], 'architecture': info['Architecture']}, 'E_IMAGE', 'Image platform and interpreter disagree')
        record.update(image_id=image_id, status='passed', measured_at=time.time(), image_size_bytes=info.get('Size'),
                      target_attestation='actual image OS/architecture; requested device tracked separately')
        return record
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise BioPackError('E_RUNTIME_HOST', 'Container inventory unavailable: ' + str(exc)) from exc


def database_path():
    return Path(os.environ.get('BIOPACK_ENVIRONMENT_REGISTRY', Path.home() / '.biopack/environments.sqlite3'))


def connect():
    path = database_path(); path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=20)
    db.execute('CREATE TABLE IF NOT EXISTS images (image_id TEXT PRIMARY KEY, record TEXT NOT NULL)')
    return db


def source_revisions(source):
    values = []
    for s in source.get('snapshots', []):
        if s.get('commit') or s.get('snapshot_sha256'):
            values.append((str(s.get('original', '')).removesuffix('.git').rstrip('/').lower(), s.get('commit') or s.get('snapshot_sha256')))
    return sorted(set(values))


def capability_sources(cap, report):
    return source_revisions({'snapshots': [s for s in report['sources'] if s['source_id'] in cap['source_ids'] and s.get('source_dir')]})


def asset_identity(assets):
    return sorted((a['filename'], a['sha256'], a.get('compatibility', '')) for a in assets)


def recipe_identity(generated, sources):
    # Arbitrary install commands may depend on the exact source tree and are never
    # treated as covered merely because a similarly named package is installed.
    value = {'apt_packages': sorted(generated.get('apt_packages', [])), 'install_commands': generated.get('install_commands', []),
             'sources': sources if generated.get('install_commands') else []}
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def register_inventory(record):
    require(re.fullmatch(r'sha256:[0-9a-f]{64}', record.get('image_id', '')), 'E_IMAGE', 'Invalid inventory image identity')
    db = connect()
    try:
        previous = db.execute('SELECT record FROM images WHERE image_id=?', (record['image_id'],)).fetchone()
        old = json.loads(previous[0]) if previous else {}
        # Complete measurements cannot be replaced by legacy direct-pin summaries.
        if old.get('inventory', {}).get('coverage', {}).get('python') == 'complete_metadata' and record.get('inventory', {}).get('coverage', {}).get('python') != 'complete_metadata':
            record = {**record, 'inventory': old['inventory']}
        bindings = old.get('bindings', []) + record.get('bindings', [])
        record = {**old, **record, 'bindings': list({b['bundle']: b for b in bindings}.values())}
        db.execute('INSERT INTO images VALUES (?,?) ON CONFLICT(image_id) DO UPDATE SET record=excluded.record', (record['image_id'], json.dumps(record, ensure_ascii=False)))
        db.commit()
    finally:
        db.close()
    return record


def index_bundle(path):
    path = Path(path).resolve(); b = read_json(path)
    if not re.fullmatch(r'sha256:[0-9a-f]{64}', b.get('image_id', '')):return None
    inv = copy.deepcopy(b.get('software_inventory'))
    target = b.get('build_target')
    if not target:
        # Old records were not full inventories. Keep the evidence gap visible.
        state = path.parents[2] / 'state.json'
        saved=read_json(state) if state.is_file() else {}
        target = saved.get('target', {})
        if not target:
            for item in saved.get('capabilities',{}).values():
                for attempt in item.get('attempts',[]):
                    if attempt.get('image_id')!=b['image_id'] or not attempt.get('context'):continue
                    context=Path(attempt['context'])
                    if not context.is_absolute():context=state.parent/context
                    plan=context/'dependency-install-plan.json';manifest=context/'context-manifest.json'
                    if plan.is_file() and manifest.is_file():
                        expected=next((f['sha256'] for f in read_json(manifest)['files'] if f['path']=='dependency-install-plan.json'),None)
                        if expected==sha256(plan):target=read_json(plan).get('target',{})
    if not inv:
        receipt = b.get('installed_versions', {})
        python = receipt.get('python', '').split(' ')[0]
        inv = {'status': 'recorded_partial', 'image_id': b['image_id'], 'python': python or None,
               'python_executable': receipt.get('executable'), 'python_packages': receipt.get('installed_versions', {}),
               'r_packages': {}, 'system_packages': {}, 'platform': {'os': target.get('os'), 'architecture': target.get('architecture')},
               'python_environment': target.get('python_environment'), 'runtime_root': None,
               'coverage': {'python': 'declared_pins_only', 'r': 'not_collected', 'system': 'not_collected'}}
    require(inv.get('image_id') == b['image_id'], 'E_CHECKSUM', 'Software inventory belongs to a different image')
    binding = {'bundle': str(path), 'bundle_sha256': sha256(path), 'tool_id': b['tool']['tool_id'],
               'contract_id': b['contract_id'], 'entrypoint': b['tool'].get('original_entrypoint'),
               'sources': source_revisions(b['tool'].get('source', {})), 'assets': asset_identity(b.get('assets', [])),
               'frozen_contracts_sha256': b.get('frozen_contracts_sha256'), 'interface_sha256': b.get('interface_sha256'),
               'validation': b.get('validation', {}), 'recipe_sha256': b.get('environment_recipe_sha256')}
    return register_inventory({'image_id': b['image_id'], 'inventory': inv, 'target': target or {},
        'bindings': [binding], 'recorded_at': time.time(), 'availability': 'not_probed'})


def index_registered():
    from biopack.common import tools_registry
    paths = {t['bundle'] for t in tools_registry() if t.get('bundle')}
    sidecar = Path(os.environ.get('BIOPACK_BUNDLE_REGISTRY', Path.home() / '.biopack/bundles.json'))
    if sidecar.exists():paths.update(t['bundle'] for t in read_json(sidecar).get('history', []) if t.get('bundle'))
    indexed = []; errors = []
    for p in sorted(paths):
        try:
            row = index_bundle(p)
            if row:indexed.append(row['image_id'])
        except (OSError, ValueError, KeyError, TypeError, BioPackError) as exc:errors.append({'bundle': p, 'error': str(exc)})
    return {'status': 'passed' if not errors else 'partial', 'images': len(set(indexed)), 'bundles': len(indexed), 'errors': errors,
            'scope': 'Existing recorded evidence only; no container executed or missing versions inferred'}


def list_environments(software=None):
    db = connect()
    try:rows = [json.loads(r[0]) for r in db.execute('SELECT record FROM images ORDER BY image_id')]
    finally:db.close()
    if software:
        q = software.casefold()
        rows = [r for r in rows if any(q in name.casefold() or q in str(version).casefold() for group in ('python_packages', 'r_packages', 'system_packages') for name, version in r['inventory'].get(group, {}).items())]
    return rows


def requirements_for(cap, target, generated=None, report=None):
    env = cap['environment']
    pip = generated['pip_requirements'] if generated else env.get('pip', [])
    if generated and target.get('python_environment') == 'isolated':pip = isolated_requirements(pip)
    return {'python': env.get('python'), 'pip': pip, 'r_packages': env.get('r_packages', []),
            'apt_packages': generated.get('apt_packages', []) if generated else env.get('apt', []),
            'target': {k: target.get(k, default) for k, default in [('os', 'linux'), ('architecture', 'amd64'), ('device', 'cpu'), ('python_environment', 'inherited')]},
            'requires_gpu': env.get('requires_gpu', False),
            'recipe_sha256': recipe_identity(generated, capability_sources(cap, report)) if generated and generated.get('install_commands') and report else None}


def compare(record, requested):
    inv = record['inventory']; reasons = []; missing = []; matched = []
    target = requested.get('target', {})
    for key in ('os', 'architecture'):
        expected = target.get(key)
        actual = inv.get('platform', {}).get(key)
        if expected and actual != expected:(reasons if actual else missing).append(f'{key}: need {expected}, recorded {actual}')
    for key in ('device', 'python_environment'):
        expected = target.get(key); actual = inv.get(key) if key == 'python_environment' else record.get('target', {}).get(key)
        if expected and actual != expected:(reasons if actual else missing).append(f'{key}: need {expected}, recorded {actual}')
    if requested.get('requires_gpu') and target.get('device') != 'gpu':reasons.append('GPU requirement conflicts with target')
    if requested.get('python'):
        if not inv.get('python'):missing.append('Python version not collected')
        elif not python_compatible(requested['python'], inv['python']):reasons.append('Python version mismatch')
    installed = {canonicalize_name(k): v for k, v in inv.get('python_packages', {}).items()}
    for raw in requested.get('pip', []):
        req = Requirement(raw)
        if req.url or req.extras or req.marker:
            missing.append('Requirement needs explicit resolution before reuse: ' + raw);continue
        actual = installed.get(canonicalize_name(req.name))
        if actual is None:missing.append('Missing/unrecorded Python package: ' + req.name)
        elif not req.specifier.contains(actual, prereleases=True):reasons.append(f'{req.name}: need {req.specifier}, installed {actual}')
        else:matched.append(f'{req.name}=={actual}')
    for raw in requested.get('r_packages', []):
        m = re.fullmatch(r'([A-Za-z][A-Za-z0-9.]*)==([^\s]+)', raw)
        if not m:missing.append('R requirement needs exact name==version: ' + raw);continue
        actual = inv.get('r_packages', {}).get(m[1])
        if actual is None:missing.append('Missing/unrecorded R package: ' + m[1])
        elif not r_versions_equal(actual, m[2]):reasons.append(f'R {m[1]}: need {m[2]}, installed {actual}')
        else:matched.append('R:' + raw + ' (installed ' + actual + ')')
    for raw in requested.get('apt_packages', []):
        name, _, version = raw.partition('='); packages = inv.get('system_packages', {})
        actual = packages.get(name) or packages.get(name + ':amd64')
        if not actual:missing.append('Missing/unrecorded system package: ' + name)
        elif version and actual != version:reasons.append(f'{name}: system package version mismatch')
        else:matched.append('apt:' + name + '=' + actual)
    if requested.get('recipe_sha256') and not any(b.get('recipe_sha256') == requested['recipe_sha256'] for b in record['bindings']):missing.append('Install commands/source recipe not previously verified')
    status = 'incompatible' if reasons else 'incomplete' if missing else 'compatible_environment'
    return {'image_id': record['image_id'], 'status': status, 'matched': matched, 'conflicts': reasons, 'missing': missing,
            'extra_python_packages': max(0, len(installed) - len(requested.get('pip', []))) if inv.get('coverage',{}).get('python')=='complete_metadata' else None,
            'inventory_coverage': inv.get('coverage', {}), 'availability': 'requires_live_probe',
            'meaning': 'Environment candidate only; source, adapter, assets and contract checked separately'}


def find_candidates(requested):
    require(isinstance(requested,dict),'E_PARAMETER','Environment requirements must be an object')
    require(set(requested)<=set(('python','pip','r_packages','apt_packages','target','requires_gpu','recipe_sha256')),'E_PARAMETER','Unknown environment requirement field')
    require(isinstance(requested.get('target',{}),dict),'E_PARAMETER','target must be an object')
    require(set(requested.get('target',{}))<=set(('os','architecture','device','python_environment')),'E_PARAMETER','Unknown target field')
    require(requested.get('python') is None or isinstance(requested['python'],str) and 0<len(requested['python'])<=100,'E_PARAMETER','Invalid Python version constraint')
    require(all(isinstance(v,str) and 0<len(v)<=100 for v in requested.get('target',{}).values()),'E_PARAMETER','Target values must be strings')
    for key in ('pip','r_packages','apt_packages'):
        values=requested.get(key,[])
        require(isinstance(values,list) and len(values)<=200 and all(isinstance(v,str) and 0<len(v)<=250 for v in values),'E_PARAMETER','Invalid bounded package list: '+key)
    try:
        for raw in requested.get('pip',[]):Requirement(raw)
    except ValueError as exc:raise BioPackError('E_PARAMETER','Invalid package requirement: '+str(exc)) from exc
    rows = [compare(r, requested) for r in list_environments()]
    return sorted(rows, key=lambda r: ({'compatible_environment': 0, 'incomplete': 1, 'incompatible': 2}[r['status']], -len(r['matched']), r['extra_python_packages'] is None, r['extra_python_packages'] or 0, r['image_id']))


def select_base(cap, generated, target, report, output, enabled=True):
    requested = requirements_for(cap, target, generated, report)
    receipt = {'status': 'not_reused', 'policy': 'verified-compatible-environment', 'requirements': requested, 'candidates': [], 'probes': []}
    if enabled and capability_sources(cap, report) and any(requested.get(k) for k in ('pip','r_packages','apt_packages')):
        rows = {r['image_id']: r for r in list_environments()}
        receipt['candidates'] = find_candidates(requested)
        for candidate in receipt['candidates']:
            if candidate['status'] != 'compatible_environment':continue
            row = rows[candidate['image_id']]
            try:
                inv = verified_probe(row,Path(output).parent); refreshed = {**row, 'inventory': inv}
                check = compare(refreshed, requested)
                receipt['probes'].append({'image_id': row['image_id'], 'status': check['status'], 'check': check})
                if check['status'] != 'compatible_environment':continue
                expected_root = '/opt/biopack-isolated' if target.get('python_environment') == 'isolated' else '/opt/biopack'
                if inv.get('runtime_root') != expected_root:
                    receipt['probes'][-1]['status'] = 'incompatible_runtime_layout';continue
                register_inventory(refreshed)
                receipt.update(status='reuse_environment', image_id=row['image_id'], inventory=inv,
                    decision='Reuse installed dependencies; generate and test the new adapter; no prior scientific validation transferred')
                break
            except BioPackError as exc:
                receipt['probes'].append({'image_id': row['image_id'], 'status': 'unavailable', 'code': exc.code, 'reason': str(exc)})
                if exc.code == 'E_RUNTIME_HOST':
                    write_json(output, receipt);raise
    else:receipt['policy'] = 'disabled_by_user' if not enabled else 'insufficient_dependency_or_source_evidence'
    write_json(output, receipt)
    return receipt


def reuse_capability(cap, report, target, frozen, requests, folder, enabled=True, *, require_recipes=False):
    """Re-run a compatible existing adapter; do not clone or overwrite its bundle."""
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=True)
    receipt = {'status': 'not_reused', 'attempts': [], 'scientific_fidelity': 'not_run', 'apptainer': 'not_run', 'singularity': 'not_run'}
    sources = capability_sources(cap, report)
    requested = requirements_for(cap, target)
    if not enabled or not sources or not requests:
        write_json(folder / 'reuse.json', receipt);return receipt
    from biopack.common import contract
    from biopack.packaging.controller import run_bundle
    wanted_sources = json.dumps(sources, sort_keys=True)
    spec = contract(cap['contract_id'])
    for row in list_environments():
        if compare(row, requested)['status'] != 'compatible_environment':continue
        bindings = [b for b in row['bindings'] if b['contract_id'] == cap['contract_id']
            and b.get('entrypoint') == cap['entrypoint'] and b.get('frozen_contracts_sha256') == frozen
            and b.get('interface_sha256') == spec.get('interface_sha256')
            and json.dumps(b['sources'], sort_keys=True) == wanted_sources
            and json.dumps(b['assets']) == json.dumps(asset_identity(cap['required_assets']))
            and b.get('validation', {}).get('interface_and_execution') == 'passed']
        for binding in bindings:
            attempt = {'image_id': row['image_id'], 'bundle': binding['bundle'], 'tests': []}
            receipt['attempts'].append(attempt)
            try:
                path = Path(binding['bundle'])
                require(sha256(path) == binding['bundle_sha256'], 'E_CHECKSUM', 'Cached bundle metadata changed; re-index before reuse')
                if require_recipes:
                    artifacts=read_json(path).get('artifacts',{})
                    for filename in ('Dockerfile','Apptainer.def','build-context.zip','image.sif','image.docker.tar'):
                        item=artifacts.get({'image.sif':'sif','image.docker.tar':'docker_archive'}.get(filename,filename),{})
                        require(item.get('path')==filename and item.get('status')=='passed' and
                                (path.parent/filename).is_file() and sha256(path.parent/filename)==item.get('sha256'),
                                'E_ASSET','Rebuild needed to deliver verified build files and both image formats')
                inv = verified_probe(row,folder)
                require(compare({**row, 'inventory': inv}, requested)['status'] == 'compatible_environment', 'E_ENVIRONMENT', 'Live software inventory no longer matches')
                register_inventory({**row, 'inventory': inv})
                for n, request in enumerate(requests):
                    output = folder / f'reuse-{len(receipt["attempts"])}' / f'test-{n}'
                    result = run_bundle(path, request, output, 'docker')
                    attempt['tests'].append({'request': str(request), 'request_sha256': sha256(request),
                        'status': result['status'], 'errors': result.get('errors', []), 'output': str(output)})
                    if any(e.get('code') == 'E_RUNTIME_HOST' for e in result.get('errors', [])):
                        raise BioPackError('E_RUNTIME_HOST', 'Existing image could not execute on this host')
                attempt['status'] = 'passed' if all(t['status'] == 'passed' for t in attempt['tests']) else 'failed'
                if attempt['status'] == 'passed':
                    receipt.update(status='reused_capability', bundle=str(path), bundle_sha256=sha256(path),
                        tool_id=binding['tool_id'], image_id=row['image_id'], contract_id=cap['contract_id'],
                        decision='Reused immutable image and adapter; new inputs executed; no build/export or copied image files',
                        docker='passed', request_hashes=[sha256(p) for p in requests])
                    write_json(folder / 'reuse.json', receipt);return receipt
            except (OSError, BioPackError) as exc:
                attempt.update(status='failed', error={'code': getattr(exc, 'code', 'E_IO'), 'message': str(exc)})
                write_json(folder / 'reuse.json', receipt)
                if getattr(exc, 'code', '') == 'E_RUNTIME_HOST':raise
    write_json(folder / 'reuse.json', receipt)
    return receipt


def resolve_reused_bundle(reference):
    """Resolve only an unchanged previously indexed bundle, never a user path."""
    require(reference.get('status')=='reused_capability','E_REUSE','No successful reuse record')
    path=Path(reference['bundle']).resolve()
    known=any(r['image_id']==reference['image_id'] and any(Path(b['bundle']).resolve()==path and b['bundle_sha256']==reference['bundle_sha256'] for b in r['bindings']) for r in list_environments())
    require(known and path.is_file() and sha256(path)==reference['bundle_sha256'],'E_REUSE','Original registered delivery unavailable or changed')
    return path


def verified_probe(row, output):
    """Use an available image, or load a checksum-bound existing local archive."""
    try:return probe(row['image_id'])
    except BioPackError as exc:
        if exc.code!='E_IMAGE_UNAVAILABLE':raise
    for binding in row['bindings']:
        path=Path(binding['bundle'])
        if not path.is_file() or sha256(path)!=binding['bundle_sha256']:continue
        bundle=read_json(path);archive=bundle.get('artifacts',{}).get('docker_archive',{})
        if not archive.get('path') or not archive.get('sha256'):continue
        source=(path.parent/archive['path']).resolve()
        require(source.is_relative_to(path.parent.resolve()) and source.is_file(),'E_CHECKSUM','Cached archive path invalid')
        require(sha256(source)==archive['sha256'],'E_CHECKSUM','Cached image archive checksum mismatch')
        log=Path(output)/('restore-'+row['image_id'].split(':')[1][:16]+'.log')
        log.parent.mkdir(parents=True,exist_ok=True)
        try:
            with log.open('w',encoding='utf8') as stream:
                restored=subprocess.run(['docker','load','-i',str(source)],stdout=stream,stderr=subprocess.STDOUT,timeout=300)
        except (OSError,subprocess.TimeoutExpired) as error:raise BioPackError('E_RUNTIME_HOST','Archive restore unavailable: '+str(error)) from error
        require(restored.returncode==0,'E_RUNTIME_HOST','Local archive restore failed; see '+str(log))
        inv=probe(row['image_id']);inv['restored_from_archive']={'sha256':archive['sha256'],'log':str(log)}
        return inv
    raise BioPackError('E_IMAGE_UNAVAILABLE','No available immutable image or checksum-bound local archive')
