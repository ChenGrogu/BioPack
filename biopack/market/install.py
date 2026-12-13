"""Persistent, isolated installation attempts. No scientific validation claims."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import tarfile
import time
import uuid
from packaging.specifiers import SpecifierSet
from biopack import process
from .oci import Store, digest, write_json, read_json


def selected_sources(root):
    root = Path(root); records = {}
    later=sorted(((int(p.name.removeprefix('source-audit-')),p) for p in root.glob('source-audit-*')
                  if re.fullmatch(r'source-audit-[0-9]+',p.name) and int(p.name.removeprefix('source-audit-'))>=4),key=lambda v:v[0])
    names=['source-audit-02/sources','source-audit-03/sources','r-source-audit-02']+[str(p/'sources') for _,p in later]
    for name in names:
        for path in (root/name).glob('*/resolution.json'):
            row = read_json(path)
            row['resolution_file'] = str(path); row['resolution_sha256'] = digest(path)
            records[row['method_id']] = row
    return records


def python_series(requirement):
    spec = SpecifierSet(requirement or '')
    for series in ('3.11','3.12','3.10','3.13','3.9','3.8','3.7','3.14'):
        if spec.contains(series+'.99',prereleases=False): return series
    raise ValueError('No supported Python series satisfies the source requirement')


def require_installation_device(source,device):
    if 'installation_modes' in source:
        raise ValueError('Unknown installation_modes field; use installation_devices explicitly')
    declared=source.get('installation_devices',['cpu','gpu'])
    if not isinstance(declared,list) or not declared or any(v not in ('cpu','gpu') for v in declared):
        raise ValueError('Invalid declared installation devices')
    if device not in declared:raise ValueError('Reviewed source has no '+device.upper()+' installation variant')


def software_identity(row):
    identity={k:row.get(k) for k in ('installer','package','selected_version','source_repository','commit','source_archive_sha256')}
    # A previously frozen Git commit remains the same source after its archive
    # is cached. The archive checksum is still verified and recorded per attempt.
    if row.get('installer') in ('python_github','r_github') and row.get('commit'):
        identity['source_archive_sha256']=None
    for key in ('source_subdirectory','conda_distribution','documented_requirements','script_layout','native_build','code_archive_sha256',
                'runtime_asset_manifest_sha256','r_bioc_file_cache'):
        if row.get(key):identity[key]=row[key]
    return identity


def plan(root, *, scoped=True):
    from . import scope
    root = Path(root); groups = {}; pending = []
    sources = selected_sources(root)
    for row in sources.values():
        if row['status'] not in ('ready','source_recipe_pending'):
            pending.append({'method_id':row['method_id'],'name':row['name'],'stage':'source','status':row['status'],'reason':row.get('reason')}); continue
        installer = row.get('installer')
        if installer not in ('pypi','python_github','python_huggingface','python_script','r_script','native_source','cran','bioconductor','r_github','conda'):
            pending.append({'method_id':row['method_id'],'stage':'recipe','status':'recipe_needed'}); continue
        identity = software_identity(row)
        key = hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()[:20]
        if key not in groups:
            groups[key] = {'software_id':key,'identity':identity,'source':row,'methods':[],
                'assets':row.get('assets',[]),'scientific_analysis':'not_run','standard_interface':'not_run',
                'weights_policy':'separate assets; never bundled implicitly'}
        groups[key]['methods'].append({'method_id':row['method_id'],'name':row['name'],
            'domains':row['catalogue_record']['domains'],'category':row['catalogue_record']['category']})
    catalogue = json.loads((root/'catalogue.json').read_text(encoding='utf8'))
    result = {'created':time.time(),'catalogue_records':len(catalogue['methods']),'unique_software_candidates':len(groups),
              'software':list(groups.values()),'unresolved':pending,'publish':False}
    spec = scope.load(root) if scoped else None
    if spec is not None:
        selected = scope.select(result['software'], spec, complete=True, sources=sources)
        result = {**result, 'software': selected, 'unique_software_candidates': len(selected),
                  'unresolved': [], 'build_scope': scope.summary(spec)}
    # Keep the historical all-catalogue inventory independent from the active queue.
    stamp = str(time.time_ns()); write_json(root/'plans'/f'{stamp}.json',result)
    write_json(root/('selected-plan.json' if spec else 'install-plan.json'),result)
    return result


def context_tar(files):
    result = io.BytesIO()
    with tarfile.open(fileobj=result,mode='w') as tar:
        for name, value in files.items():
            if not re.fullmatch(r'[A-Za-z0-9_.+-]+',name): raise ValueError('Unsafe build-context path')
            content = value.encode() if isinstance(value,str) else value
            info = tarfile.TarInfo(name); info.size = len(content); info.mode = 0o644
            tar.addfile(info,io.BytesIO(content))
    return result.getvalue()


def write_context(files,path):
    with tarfile.open(path,'x') as tar:
        # Docker stdin auto-detection does not consistently recognize a leading
        # PAX extension header. Put the Dockerfile first and normalize host-only
        # file metadata while keeping source bytes exactly intact.
        for name in sorted(files,key=lambda n:(n!='Dockerfile',n)):
            value=files[name]
            if not re.fullmatch(r'[A-Za-z0-9_.+-]+',name):raise ValueError('Unsafe build-context path')
            if isinstance(value,Path):
                if not value.is_file() or value.is_symlink():raise ValueError('Source must be a regular file')
                info=tar.gettarinfo(str(value),arcname=name)
                info.uid=info.gid=0;info.uname=info.gname='';info.mtime=0;info.mode=0o644;info.pax_headers={}
                with value.open('rb') as stream:tar.addfile(info,stream)
            else:
                content=value.encode() if isinstance(value,str) else value
                info=tarfile.TarInfo(name);info.size=len(content);info.mode=0o644
                tar.addfile(info,io.BytesIO(content))


PROBE = r'''
import importlib, json, pathlib, shutil, sys
try:
    import importlib.metadata as m
except ImportError:
    import importlib_metadata as m
package, expected = sys.argv[1:3]
native=json.loads(pathlib.Path('/opt/biopack-install/native-tools.json').read_text())
native_tools={name:shutil.which(name) for name in native}
missing=[name for name,path in native_tools.items() if not path]
if missing:raise RuntimeError('Declared native dependency unavailable: '+', '.join(missing))
d=m.distribution(package)
if expected and d.version != expected: raise RuntimeError('Installed version differs from selected source')
names=(d.read_text('top_level.txt') or '').split()
if not names:
    names=sorted({str(p).split('/')[0] for p in d.files or [] if str(p).endswith('/__init__.py') and len(str(p).split('/'))==2})
names=[n for n in names if n.isidentifier() and not n.startswith('_') and n not in ('test','tests')]
evidence_path=pathlib.Path('/opt/biopack-install/probe-wheel.json')
wheel_check={}
if evidence_path.exists():
    wheel_check=json.loads(evidence_path.read_text())
    report=json.loads(evidence_path.with_name('install-report.json').read_text())
    hashes=[x['download_info']['archive_info']['hashes']['sha256'] for x in report['install']
            if x['metadata']['name'].lower().replace('_','-')==package.lower().replace('_','-')]
    if hashes != [wheel_check['sha256']] or d.version!=wheel_check['version'] or package!=wheel_check['package']:
        raise RuntimeError('Different release from inspected wheel')
    files={str(p) for p in d.files or []}
    module=wheel_check['module']
    if module not in names or module+'/__init__.py' not in files:
        raise RuntimeError('Inspected public module is missing')
    for n in wheel_check['metadata_only']:
        if n not in names or any(p==n or p.startswith((n+'/',n+'.')) for p in files):
            raise RuntimeError('Installed files differ from inspected wheel for '+n)
        names.remove(n)
    public=importlib.import_module(module)
    for name in wheel_check['callables']:
        if not callable(getattr(public,name,None)):
            raise RuntimeError('Public callable not found: '+module+'.'+name)
results=[]
for name in names:
    importlib.import_module(name); results.append(name)
entrypoints=[{'name':e.name,'target':e.value} for e in d.entry_points if e.group=='console_scripts']
if not names and not entrypoints: raise RuntimeError('No importable package or registered command found')
for e in d.entry_points:
    if e.group=='console_scripts':
        target=e.load()
        if not callable(target):raise RuntimeError('Registered command target is not callable: '+e.name)
print(json.dumps({'package':d.metadata['Name'],'version':d.version,'imports':results,'entrypoints':entrypoints,'native_tools':native_tools,
 'wheel_entrypoint_check':wheel_check,
 'packages':sorted([{'name':v.metadata['Name'],'version':v.version} for v in m.distributions()],key=lambda v:v['name'].lower()),
 'meaning':'Offline installation/import check only; scientific analysis and standard interface are not validated'}))
'''


def python_recipe(software, base):
    src = software['source']; package = src['package']
    if not re.fullmatch(r'[A-Za-z0-9_.-]+',package): raise ValueError('Invalid package name')
    if src['installer']=='pypi':
        version=src['selected_version']
        if not re.fullmatch(r'[A-Za-z0-9_.+!-]+',version): raise ValueError('Invalid package version')
        requirement=f'{package}=={version}'
    elif src.get('source_archive'):
        archive=Path(src['source_archive'])
        if digest(archive)!=src['source_archive_sha256']:raise ValueError('Pinned Python archive changed')
        requirement='/opt/biopack-install/source.tar.gz'
    else:
        repo=src['source_repository']; commit=src['commit']
        if not re.fullmatch(r'[a-z0-9_.-]+/[a-z0-9_.-]+',repo) or not re.fullmatch(r'[0-9a-f]{40}',commit): raise ValueError('Unpinned Git source')
        requirement=f'https://codeload.github.com/{repo}/tar.gz/{commit}'
    if src.get('source_subdirectory'):
        from .subdirectory import safe_subdirectory
        directory=safe_subdirectory(src['source_subdirectory'])
        if requirement.startswith('/'):requirement='file://'+requirement
        requirement+='#subdirectory='+directory
    # No host environment, credentials, source commands or user-state files enter this context.
    source_mount='--mount=type=bind,source=source.tar.gz,target=/opt/biopack-install/source.tar.gz ' if src.get('source_archive') else ''
    dockerfile = '\n'.join([f'FROM {base}', 'USER root', 'WORKDIR /opt/biopack-install',
        # Native package environments must not inherit a controller's import path.
        # Dependency checking still covers every distribution in this interpreter.
        'ENV PYTHONPATH="" PYTHONNOUSERSITE=1',
        'RUN python -m pip --version >/dev/null 2>&1 || python -m ensurepip --upgrade',
        'COPY requirements.txt probe.py native-tools.json ./',
        'RUN '+source_mount+'python -m pip install --no-cache-dir --report install-report.json -r requirements.txt && python -m pip check',
        'ENV HOME=/tmp PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/matplotlib NUMBA_CACHE_DIR=/tmp/numba',
        'WORKDIR /work', 'USER 65532:65532', 'ENTRYPOINT []', 'CMD ["python"]',''])
    # Some upstream distributions omit dependencies documented in their README.
    # Explicit reviewed additions are evidence, not arbitrary shell instructions.
    from packaging.requirements import Requirement
    additions=src.get('documented_requirements',[])
    if not isinstance(additions,list) or (additions and not src.get('documented_requirements_evidence')):
        raise ValueError('Additional dependencies require source evidence')
    for text in additions:
        if not isinstance(text,str) or '\n' in text or '\r' in text:
            raise ValueError('Invalid documented dependency')
        parsed=Requirement(text)
        if parsed.url:raise ValueError('Documented dependencies must use package registry requirements')
    native=src.get('system_requirements',[])
    if not isinstance(native,list) or any(not isinstance(v,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.+-]*',v) for v in native):
        raise ValueError('Native dependencies must be explicit executable names')
    from .probe_support import dependencies as probe_dependencies, wheel_evidence
    check_dependencies=probe_dependencies(src)
    files={'Dockerfile':dockerfile,'requirements.txt':'\n'.join([requirement,*additions,*check_dependencies])+'\n','probe.py':PROBE,'native-tools.json':json.dumps(native)}
    evidence=wheel_evidence(src)
    if evidence:
        files['probe-wheel.json']=json.dumps(evidence)
        files['Dockerfile']=dockerfile.replace('COPY requirements.txt probe.py native-tools.json ./',
                                              'COPY requirements.txt probe.py native-tools.json probe-wheel.json ./')
    version_source=src.get('archive_version_metadata')
    if version_source is not None:
        # An archive lacks Git tags. Apply verified release metadata only to the
        # selected source wheel, never to the dependency installation process.
        version=src.get('selected_version')
        from packaging.version import Version,InvalidVersion
        try:Version(version)
        except (InvalidVersion,TypeError):raise ValueError('Archive version metadata needs an exact release version')
        if (not isinstance(version_source,dict) or version_source.get('version')!=version
            or version_source.get('commit')!=src.get('commit') or not version_source.get('evidence')
            or not re.fullmatch(r'[0-9a-f]{40}',src.get('commit',''))
            or not re.fullmatch(r'[A-Za-z0-9_.+!-]+',version)
            or src['installer']!='python_github' or not src.get('source_archive')):
            raise ValueError('Archive version metadata must match a pinned Git source and verified release')
        import shlex
        replacement=('RUN '+source_mount+'SETUPTOOLS_SCM_PRETEND_VERSION='+shlex.quote(version)+
            ' python -m pip wheel --no-cache-dir --no-deps --wheel-dir wheelhouse '+shlex.quote(requirement)+'\n'+
            'RUN python -m pip install --no-cache-dir --report install-report.json wheelhouse/*.whl -r requirements.txt && python -m pip check')
        old='RUN '+source_mount+'python -m pip install --no-cache-dir --report install-report.json -r requirements.txt && python -m pip check'
        files['Dockerfile']=dockerfile.replace(old,replacement)
        files['requirements.txt']='\n'.join([*additions,*check_dependencies])+'\n'
    if src.get('source_archive'):files['source.tar.gz']=Path(src['source_archive'])
    return files


def inspect(image):
    import subprocess
    events=[]
    # Retry only this read-only request. A delayed WSL client must not cause a
    # second build/analysis submission, or an automatic daemon/WSL restart.
    for attempt in range(3):
        started=time.time()
        try:
            r=process.run(['docker','image','inspect',image],capture_output=True,text=True,
                          encoding='utf8',errors='replace',timeout=45)
        except subprocess.TimeoutExpired:
            events.append({'attempt':attempt+1,'status':'transport_timeout','seconds':time.time()-started})
        else:
            events.append({'attempt':attempt+1,'exit_code':r.returncode,'seconds':time.time()-started})
            if not r.returncode:
                result=json.loads(r.stdout)[0];result['_biopack_read_attempts']=events
                return result
            if r.returncode not in (-1,4294967295):
                from .runtime_guard import ensure_available
                ensure_available()
                raise RuntimeError('Image unavailable: '+r.stderr[-1000:])
        if attempt<2:time.sleep(attempt+1)
    from .runtime_guard import ensure_available
    ensure_available()
    raise RuntimeError('Runtime image inspection unavailable after read-only retries: '+json.dumps(events))


def run_command(argv, log, receipt, separate_stderr=False, **kwargs):
    started=time.time()
    from contextlib import nullcontext
    from .command_gate import claim
    error_log=Path(log).with_suffix('.stderr.log')
    def gate_event(fields):
        receipt.update(command=argv,started=started,**fields)
        write_json(Path(log).with_suffix('.command.json'),receipt)
    with claim(argv,gate_event):
        with Path(log).open('wb') as stream, (error_log.open('wb') if separate_stderr else nullcontext(None)) as errors:
            p=process.Popen(argv,stdout=stream,stderr=errors if separate_stderr else -2,**kwargs)
            receipt.update(client_pid=p.pid,command=argv,started=started,runtime_client_started=time.time())
            write_json(Path(log).with_suffix('.command.json'),receipt)
            code=p.wait()
    receipt.update(exit_code=code,finished=time.time(),seconds=time.time()-started)
    write_json(Path(log).with_suffix('.command.json'),receipt)
    if code:
        from .runtime_guard import ensure_available
        ensure_available()
        raise RuntimeError(f'Command failed ({code}); see {log}')


def install_one(root, software, base, retry=False, variant='default', gpu=False):
    from .scope import restrict_one, existing
    software=restrict_one(root,software,gpu)
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,48}',variant):raise ValueError('Invalid image variant')
    identity=software['software_id'] if variant=='default' else software['software_id']+'--'+variant
    if not re.fullmatch(r'[a-zA-Z0-9_.-]+',identity):raise ValueError('Invalid software identity')
    locks=Path(root)/'locks';locks.mkdir(parents=True,exist_ok=True)
    # OS locks are released on process exit. A second caller cannot create a
    # duplicate attempt between the previous-record check and directory creation.
    scoped='target_devices' in software
    lock_id=software['software_id']+('--gpu' if gpu else '') if scoped else identity
    with (locks/(lock_id+'.lock')).open('a+b') as handle:
        if handle.tell()==0:handle.write(b'\0');handle.flush()
        handle.seek(0)
        if os.name=='nt':
            import msvcrt
            try:msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            except OSError as exc:raise RuntimeError('Installation is already claimed: '+identity) from exc
        else:
            import fcntl
            try:fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError as exc:raise RuntimeError('Installation is already claimed: '+identity) from exc
        try:
            if scoped:
                prior=existing(root,software['software_id'],'gpu' if gpu else 'cpu')
                if prior:return prior
                if (Path(root)/'STOP').exists():
                    raise RuntimeError('Market campaign is stopped. No new attempt was submitted.')
            return _install_one_locked(root,software,base,retry,variant,gpu)
        finally:
            handle.seek(0)
            if os.name=='nt':msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(handle,fcntl.LOCK_UN)


def _install_one_locked(root, software, base, retry=False, variant='default', gpu=False):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,48}',variant):raise ValueError('Invalid image variant')
    if gpu and variant=='default':raise ValueError('GPU variant needs an explicit environment identifier')
    environment_id=software['software_id'] if variant=='default' else software['software_id']+'--'+variant
    root=Path(root); attempts=root/'installations'/environment_id; attempts.mkdir(parents=True,exist_ok=True)
    previous=sorted(attempts.glob('*/attempt.json'))
    if previous:
        last=read_json(previous[-1])
        if not retry or last['status'] in ('running','installation_checked'): return last
    from .runtime_guard import ensure_available
    ensure_available()
    attempt=attempts/f'{len(previous)+1:03d}';attempt.mkdir()
    record={'software_id':software['software_id'],'environment_id':environment_id,'variant':variant,
        'gpu_requested':gpu,'gpu_execution':'not_run','methods':software['methods'],'attempt':str(attempt),
        'status':'running','phase':'base_check','started':time.time(),'source':software['source']['resolution_file'],
        'source_sha256':software['source']['resolution_sha256'],'controller_sha256':digest(__file__),
        'runtime':process.wsl_distribution() or 'native','base':base,'installation':'not_run','offline_probe':'not_run',
        'scientific_analysis':'not_run','standard_interface':'not_run','oci':'not_run','sif':'not_run',
        'assets':'separate; asset validation is not part of installation','human_interventions':[]}
    controller_files={p.name:digest(p) for p in Path(__file__).parent.glob('*.py')}
    controller_files['../process.py']=digest(process.__file__)
    record['controller_files']=controller_files
    record['controller_tree_sha256']=hashlib.sha256(json.dumps(controller_files,sort_keys=True).encode()).hexdigest()
    write_json(attempt/'attempt.json',record)
    try:
        require_installation_device(software['source'],'gpu' if gpu else 'cpu')
        from .runtime_assets import resources,bind_arguments,import_cache
        resource_rows=resources(software['source'],root/'assets')
        external=import_cache(software,root/'assets',process.settings())
        if external:
            record['import_cache']=process.settings()['market_import_caches'][software['software_id']]
            resource_rows.extend(external)
        if resource_rows:record['runtime_assets']={'files':resource_rows,'validation':'sha256_verified','mount_mode':'read_only','cache':'job-local temporary copy'}
        if shutil.disk_usage(root).free < 30*1024**3: raise RuntimeError('Less than 30 GiB free on campaign drive; stopped before starting a new build')
        image=inspect(base);record['base_image_id']=image['Id'];record['base_layers']=image['RootFS']['Layers']
        record['base_inspection']=image.get('_biopack_read_attempts',[])
        frozen='biopack/market-base:'+image['Id'][7:27]
        process.run(['docker','tag',image['Id'],frozen],capture_output=True,check=True)
        from .source_archive import prepare
        record['phase']='source_download';write_json(attempt/'attempt.json',record)
        software={**software,'source':prepare(software['source'],root)}
        if software['source'].get('source_archive'):
            record['source_archive_sha256']=software['source']['source_archive_sha256']
        is_r=software['source']['installer'] in ('cran','bioconductor','r_github','r_script')
        is_script=software['source']['installer'] in ('python_script','r_script')
        if is_script:
            from .script_recipe import recipe
            files=recipe(software,frozen)
        elif is_r:
            from .r_recipe import recipe
            files=recipe(software,frozen)
        elif software['source']['installer']=='conda':
            from .conda import recipe
            files=recipe(software,frozen)
        elif software['source']['installer']=='native_source':
            from .native_source import recipe
            files=recipe(software,frozen)
        else:files=python_recipe(software,frozen)
        lock=process.settings().get('market_requirement_locks',{}).get(software['software_id'])
        if lock is not None:
            from .requirement_lock import pin_archive
            if software['source']['installer']!='python_github' or 'source.tar.gz' not in files:
                raise ValueError('Dependency lock requires a pinned GitHub Python archive')
            files['source.tar.gz'],record['dependency_lock']=pin_archive(files['source.tar.gz'],lock)
        ctx=attempt/'context';ctx.mkdir()
        for name,value in files.items():
            if isinstance(value,Path):shutil.copy2(value,ctx/name)
            else:(ctx/name).write_bytes(value if isinstance(value,bytes) else value.encode())
        tarpath=attempt/'context.tar';write_context(files,tarpath);record['context_sha256']=digest(tarpath)
        tag='biopack/market:'+environment_id+'-'+attempt.name
        record['phase']='installation';write_json(attempt/'attempt.json',record)
        with tarpath.open('rb') as inp:
            run_command(['docker','build','--pull=false','--network','default','--progress','plain','--label',
                'org.biopack.market='+software['software_id'],'-t',tag,'-'],attempt/'build.log',{},stdin=inp)
        actual=inspect(tag);record.update(image_tag=tag,image_id=actual['Id'],image_bytes=actual['Size'],
            layers=actual['RootFS']['Layers'],installation='passed',phase='offline_probe')
        record['image_inspection']=actual.get('_biopack_read_attempts',[])
        write_json(attempt/'attempt.json',record)
        source=software['source'];expected=source['selected_version'] if source['installer']=='pypi' or source.get('archive_version_metadata') else ''
        probe_argv=['Rscript','/opt/biopack-install/probe.R'] if is_r else ['python','/opt/biopack-install/probe.py',source['package'],expected]
        if source['installer']=='conda':probe_argv=['/usr/local/bin/python','/opt/biopack-install/probe.py']
        command=['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges',
            '--tmpfs','/tmp:rw,nosuid,size=1g','--memory','6g','--cpus','2','--pids-limit','256',
            '--name','biopack-market-probe-'+uuid.uuid4().hex[:12],*bind_arguments(resource_rows),actual['Id'],*probe_argv]
        run_command(command,attempt/'offline-probe.log',{},separate_stderr=True)
        probe_text=(attempt/'offline-probe.log').read_text(encoding='utf8',errors='replace')
        probe=json.loads(next(line for line in reversed(probe_text.splitlines()) if line.startswith('{')))
        write_json(attempt/'software-inventory.json',probe);record.update(offline_probe='passed',phase='oci_export')
        if gpu:
            from .gpu import probe_image,verify_cuda_package
            record['phase']='cuda_package';write_json(attempt/'attempt.json',record)
            record['cuda_package']=verify_cuda_package(actual['Id'],attempt)
            gpu_result=probe_image(actual['Id'],attempt)
            record['gpu_execution']=gpu_result['status']
            record['gpu_evidence']=str(attempt/'gpu-result.json')
            record['phase']='oci_export'
        write_json(attempt/'attempt.json',record)
        from .content_transport import configuration,export
        content_settings=configuration()
        if content_settings:
            receipt=export(root,actual,environment_id+'-'+attempt.name,attempt,content_settings)
        else:
            receipt=export_archive_stream(root,tag,actual,environment_id+'-'+attempt.name,attempt)
        record.update(oci='passed',oci_receipt=receipt,status='installation_checked',phase='finished',finished=time.time())
        write_json(attempt/'archive-location.json',{'store':str(root/'oci-store'),'reference':receipt['reference'],
            'original_export_sha256':receipt['archive_sha256'],'transport':receipt['provenance']['transport']})
        invocation='Rscript /work/your_analysis.R' if is_r else 'python /work/your_analysis.py'
        if source['installer']=='conda':invocation=' '.join(source['native_probes'][0]['argv'])
        if source['installer']=='native_source':
            from .native_source import usage_command
            invocation=usage_command(source)
        from .runtime_assets import usage_mount
        mount, manifest_sha256 = usage_mount(source, record)
        device_flags = '--gpus all ' if gpu else ''
        usage=f'''# {', '.join(m['name'] for m in software['methods'])}\n\nSoftware: {source['package']} {probe['version']}\n\nImage: `{tag}`\n\nThis image passed installation and an offline import/entrypoint check. Scientific workflows and standard input/output interfaces still require validation.\n\nExport from the shared store with reference `{receipt['reference']}`. The exported image can then be loaded and tagged for local use.\n\n```bash\ndocker load --input image.oci.tar\ndocker tag {actual['Id']} {tag}\ndocker run --rm --network none {device_flags}{mount}-v "$PWD:/work" {tag} {invocation}\n```\n\nOfficial documentation: {source['catalogue_record'].get('official_docs_url','')}\n\nModel weights and references are separate assets. No weights are silently downloaded during offline execution.\n'''
        (attempt/'README.md').write_text(usage,encoding='utf8')
        if resource_rows:
            with (attempt/'README.md').open('a',encoding='utf8') as stream:
                stream.write('\n## Resources required before loading the package\n\nPlace the verified manifest and its files in `./assets/` before running the command above. The container mounts this directory read-only.\n\nResource manifest SHA256: '+manifest_sha256+'\n')
                if source.get('r_bioc_file_cache'):
                    stream.write('\nR_PROFILE_USER initializes an ordinary BiocFileCache in the job temporary directory. If using Rscript --vanilla, explicitly source /opt/biopack-install/resource-startup.R before loading the method.\n')
        if source.get('version_reporting_note'):
            with (attempt/'README.md').open('a',encoding='utf8') as stream:
                stream.write('\n## Upstream version reporting\n\n'+source['version_reporting_note']+'\n')
        with (attempt/'README.md').open('a',encoding='utf8') as stream:
            if 'dependency_lock' in record:
                stream.write('\n## Dependency versions\n\nPinned floating dependencies for this build. '
                             'See attempt.json for the original and locked archive checksums.\n')
                for old,new in record['dependency_lock']['changes'].items():
                    stream.write('\n- `'+old+'` → `'+new+'`\n')
            if external:
                stream.write('\n## Offline import cache\n\nKeep the verified asset directory outside the image. '
                             'Mount the directory containing manifest.json read-only at `'+
                             str(external[0]['container_path']).rsplit('/',1)[0]+
                             '` under the job-local /tmp. See attempt.json for the exact file digests.\n')
            for label,key in [('Version selection','version_selection'),('Runtime selection','runtime_selection'),
                              ('Device requirement','analysis_device_requirement'),('Build compatibility','build_compatibility_note'),
                              ('Other workflows','optional_workflows'),('Analysis prerequisites','analysis_readiness')]:
                if source.get(key):stream.write('\n## '+label+'\n\n'+source[key]+'\n')
            if source.get('portability_limits'):
                stream.write('\n## Portability limits\n\n'+'\n'.join('- '+item for item in source['portability_limits'])+'\n')
            for label,key in [('Required assets','assets'),('External dependency requirements','external_dependencies')]:
                if source.get(key):stream.write('\n## '+label+'\n\n```json\n'+json.dumps(source[key],ensure_ascii=False,indent=2)+'\n```\n')
            if source.get('additional_usage'):
                stream.write('\n## Additional upstream commands\n\n```text\n'+'\n'.join(source['additional_usage'])+'\n```\n')
        if is_script:
            with (attempt/'README.md').open('a',encoding='utf8') as stream:
                stream.write('\n## Upstream source scripts\n\nSource files are installed at `/opt/biopack-method`. The image retains the upstream scripts without algorithm changes. Documented native entrypoints:\n\n```text\n'+'\n'.join(source['script_layout']['entrypoints'])+'\n```\n\nProvide the documented data and external assets before analysis. These entrypoints have not been qualified on a scientific dataset by this installation campaign.\n')
        if source['installer']=='native_source':
            with (attempt/'README.md').open('a',encoding='utf8') as stream:
                stream.write('\nNative source is installed at `/opt/biopack-method`; executables are on PATH. Original source checksums, compiler commands and dependency versions are retained in the source receipt and software inventory.\n')
        if gpu:
            with (attempt/'README.md').open('a',encoding='utf8') as stream:
                stream.write(f'\n## GPU variant\n\nVariant: `{variant}`. Actual GPU operation check: **{record["gpu_execution"]}**. See `gpu-result.json` for PyTorch, CUDA, device and execution evidence. A GPU tensor check does not validate the biological workflow.\n\nUse `docker run --gpus all ...`; NVIDIA Container Toolkit and a compatible host NVIDIA driver are required. Weights stay in a separate read-only `/assets` mount. SIF GPU execution uses `singularity exec --nv` after separate SIF conversion and verification; it has not been tested by this installation check.\n')
    except Exception as exc:
        from .runtime_guard import RuntimeUnavailable
        unavailable=isinstance(exc,RuntimeUnavailable)
        field={'installation':'installation','offline_probe':'offline_probe','oci_export':'oci'}.get(record['phase'])
        if field and record[field]!='passed':record[field]='blocked' if unavailable else 'failed'
        record.update(status='blocked' if unavailable else 'failed',reason=f'{type(exc).__name__}: {exc}',finished=time.time())
        if unavailable:record['error_code']=exc.code
    record['seconds']=record['finished']-record['started'];write_json(attempt/'attempt.json',record)
    return record


def export_archive_stream(root,tag,actual,reference,attempt):
        with (attempt/'export.log').open('wb') as log:
            exported=process.Popen(['docker','save',tag],stdout=-1,stderr=log)
            def finish():
                if exported.wait():raise RuntimeError('Docker archive export failed')
            try:
                receipt=Store(root/'oci-store').import_stream(exported.stdout,reference,
                    provenance={'attempt':str(attempt),'image_id':actual['Id'],'scientific_analysis':'not_run','transport':'docker save stream'},finish=finish)
            finally:
                exported.stdout.close()
                if exported.poll() is None:exported.terminate();exported.wait()
        return receipt


def batch(root, bases, retry=False):
    from .scope import remaining
    root=Path(root); todo=plan(root)
    queue={'status':'running','started':time.time(),'worker_pid':os.getpid(),'controller_sha256':digest(__file__),
           'eligible':0,'deferred':[],'completed_attempts':[]}
    queue_path=root/'queues'/f'{time.time_ns()}.json';write_json(queue_path,queue)
    for software in remaining(root,todo['software'],'cpu'):
        if (root/'STOP').exists():queue['status']='stopped_after_current_attempt';break
        try:require_installation_device(software['source'],'cpu')
        except ValueError as exc:
            queue['deferred'].append({'software_id':software['software_id'],'reason':str(exc)});continue
        if software['source']['installer'] in ('pypi','python_github','python_huggingface','python_script','native_source'):
            try:series=python_series(software['source'].get('requires_python'))
            except (ValueError,TypeError) as exc:
                queue['deferred'].append({'software_id':software['software_id'],'reason':str(exc),
                    'requires_python':software['source'].get('requires_python')});continue
        elif software['source']['installer'] in ('cran','bioconductor','r_github','r_script'):
            series='bioc-'+str(software['source'].get('bioconductor_release','3.23'))
        elif software['source']['installer']=='conda':series='conda'
        else:
            queue['deferred'].append({'software_id':software['software_id'],'reason':'Pinned source archive/installer still needed'});continue
        if series not in bases:
            queue['deferred'].append({'software_id':software['software_id'],'reason':'Required base family not prepared','family':series});continue
        queue['eligible']+=1
        from .families import select
        base=select(software['source'],series,bases) if series[0].isdigit() else bases[series]
        result=install_one(root,software,base,retry=retry)
        queue['completed_attempts'].append({'attempt':result['attempt'],'status':result['status']});write_json(queue_path,queue)
        print(json.dumps({'methods':[m['name'] for m in software['methods']],'status':result['status'],'attempt':result['attempt']},ensure_ascii=True),flush=True)
    if queue['status']=='running':queue['status']='eligible_queue_finished'
    queue['finished']=time.time();write_json(queue_path,queue)


def batch_parallel(root,bases,workers=2,software=None,retry_changed_base=False):
    from .scope import remaining
    from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED
    from .families import select
    if workers not in (1,2):raise ValueError('This local scheduler allows one or two CPU installation workers')
    root=Path(root);todo=software if software is not None else plan(root)['software']
    todo=remaining(root,todo,'cpu')
    queue={'status':'running','kind':'cpu_parallel','started':time.time(),'worker_pid':os.getpid(),
        'workers':workers,'controller_sha256':digest(__file__),'completed_attempts':[],'deferred':[]}
    target=root/'queues'/f'cpu-parallel-{time.time_ns()}.json';write_json(target,queue)
    jobs=[]
    for item in todo:
        source=item['source'];kind=source['installer']
        try:
            require_installation_device(source,'cpu')
            if kind in ('pypi','python_github','python_huggingface','python_script','native_source'):series=python_series(source.get('requires_python'))
            elif kind in ('cran','bioconductor','r_github','r_script'):series='bioc-'+str(source.get('bioconductor_release','3.23'))
            elif kind=='conda':series='conda'
            else:raise ValueError('No registered installation recipe')
            if series not in bases:raise ValueError('Required base family not prepared: '+series)
            base=select(source,series,bases) if series[0].isdigit() else bases[series]
            jobs.append((item,base))
        except (ValueError,TypeError) as exc:queue['deferred'].append({'software_id':item['software_id'],'reason':str(exc)})
    queue['eligible']=len(jobs);write_json(target,queue)
    iterator=iter(jobs);pending={}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while True:
            while len(pending)<workers and not (root/'STOP').exists():
                job=next(iterator,None)
                if job is None:break
                item,base=job
                decision=None
                if retry_changed_base:
                    from .retry_policy import changed_base
                    decision=changed_base(root,item['software_id'],base)
                if decision:
                    queue.setdefault('retry_decisions',[]).append({'software_id':item['software_id'],**decision});write_json(target,queue)
                    future=pool.submit(install_one,root,item,base,retry=True)
                else:future=pool.submit(install_one,root,item,base)
                pending[future]=item
            if not pending:break
            done,_=wait(pending,return_when=FIRST_COMPLETED)
            for future in done:
                item=pending.pop(future)
                try:
                    result=future.result();record={'methods':[m['name'] for m in item['methods']],
                        'attempt':result['attempt'],'status':result['status'],'software_id':item['software_id']}
                except Exception as exc:record={'software_id':item['software_id'],'status':'coordinator_failed','reason':str(exc)}
                queue['completed_attempts'].append(record);write_json(target,queue)
                print(json.dumps(record,ensure_ascii=True),flush=True)
            if (root/'STOP').exists():queue['status']='stopped_after_current_attempt'
    if queue['status']=='running':queue['status']='eligible_queue_finished'
    queue['finished']=time.time();write_json(target,queue)
    return queue
