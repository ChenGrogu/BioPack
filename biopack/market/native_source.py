"""Build reviewed native source inside containers, retaining original bytes."""
import json,re,shlex
from pathlib import Path
from packaging.requirements import Requirement
from .oci import digest


def usage_command(source):
    """Return shell-quoted, reviewed argv usable outside the source directory."""
    argv=list(source.get('native_usage_argv') or source['native_build']['probes'][0]['argv'])
    if not argv or any(not isinstance(v,str) or not v or any(c in v for c in '\0\n\r') for v in argv):
        raise ValueError('Invalid native usage argument vector')
    if argv[0].startswith('bin/'):argv[0]='/opt/biopack-method/'+argv[0]
    if '-jar' in argv:
        index=argv.index('-jar')+1
        if index>=len(argv):raise ValueError('Missing JAR path')
        if not argv[index].startswith('/'):argv[index]='/opt/biopack-method/'+argv[index]
    return shlex.join(argv)

BUILD = '''import hashlib,json,pathlib,subprocess
c=json.loads(pathlib.Path('/opt/biopack-install/source.json').read_text())
for item in c.get('build_inputs',[]):
    path=pathlib.Path('/opt/biopack-build-inputs')/item['name']
    with path.open('rb') as stream:
        checksum=hashlib.sha256()
        for chunk in iter(lambda:stream.read(1024*1024),b''):checksum.update(chunk)
    assert checksum.hexdigest()==item['sha256'], 'Pinned build input changed'
for argv in c['build_commands']:
    subprocess.run(argv,cwd='/opt/biopack-method',check=True)
'''

PROBE = '''import hashlib,importlib,json,pathlib,subprocess,sys
try:
    import importlib.metadata as m
except ImportError:
    import importlib_metadata as m
c=json.loads(pathlib.Path('/opt/biopack-install/source.json').read_text())
root=pathlib.Path('/opt/biopack-method');sys.path.insert(0,str(root))
for f in c['files']:
    assert hashlib.sha256((root/f['path']).read_bytes()).hexdigest()==f['sha256'], 'Original source changed'
commands=[]
for p in c['probes']:
    r=subprocess.run(p['argv'],cwd=root,capture_output=True,text=True,errors='replace',timeout=p.get('timeout_seconds'))
    output=r.stdout+r.stderr
    if r.returncode not in p['exit_codes'] or not output.strip() or p['contains'] not in output:
        raise RuntimeError('Native installation probe failed: '+output[-2000:])
    commands.append({'argv':p['argv'],'exit_code':r.returncode,'output':output[-8000:], 'timeout_seconds':p.get('timeout_seconds')})
for module in c['python_modules']:
    actual=pathlib.Path(importlib.import_module(module).__file__).resolve()
    assert root in actual.parents, 'A different installed wrapper was imported'
native=subprocess.run(['dpkg-query','-W','-f=${Package}\\t${Version}\\n'],check=True,capture_output=True,text=True).stdout
print(json.dumps({'package':c['name'],'version':c['version'],'source_commit':c['commit'],
 'commands':commands,'python_modules':c['python_modules'],
 'packages':[{'name':d.metadata['Name'],'version':d.version} for d in m.distributions()],
 'system_packages':[dict(zip(['name','version'],l.split('\\t',1))) for l in native.splitlines()],
 'meaning':'Offline native executable and wrapper installation check only; scientific analysis not validated'}))
'''


def recipe(software,base):
    s=software['source'];archive=Path(s['code_archive']);spec=s['native_build']
    if digest(archive)!=s['code_archive_sha256']:raise ValueError('Reviewed native source archive changed')
    if not s.get('script_evidence') or not spec.get('commands') or not spec.get('probes'):
        raise ValueError('Native builds require source evidence, commands and explicit installation probes')
    def argv_ok(argv):
        return isinstance(argv,list) and bool(argv) and all(isinstance(v,str) and v and not any(c in v for c in '\0\n\r') for v in argv)
    if any(not argv_ok(v) for v in spec['commands']):raise ValueError('Invalid native build argument vector')
    for p in spec['probes']:
        if not argv_ok(p.get('argv')) or not isinstance(p.get('contains'),str) or not p['contains']:
            raise ValueError('Native probe needs an argument vector and expected diagnostic text')
        if not p.get('exit_codes') or any(type(v)!=int or not 0<=v<=255 for v in p['exit_codes']):raise ValueError('Invalid native exit code')
        limit=p.get('timeout_seconds')
        if limit is not None and (type(limit)!=int or limit<=0):raise ValueError('Invalid explicit native probe timeout')
    apt=spec.get('system_packages',[])
    if any(not re.fullmatch(r'[a-z0-9][a-z0-9+.-]*(?:=[A-Za-z0-9.+:~_-]+)?',v) for v in apt):raise ValueError('Invalid system package')
    from .probe_support import dependencies as probe_dependencies
    deps=[*s.get('requirements',[]),*probe_dependencies(s)]
    for v in deps:
        if not isinstance(v,str) or any(c in v for c in '\0\r\n') or Requirement(v).url:raise ValueError('Invalid wrapper dependency')
    modules=spec.get('python_modules',[])
    if any(not re.fullmatch(r'[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*',v) for v in modules):raise ValueError('Invalid wrapper module')
    inputs={};mounts=[];receipts=[]
    for item in spec.get('build_inputs',[]):
        name=item.get('name','');checksum=item.get('sha256','')
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.+-]*',name) or name in inputs:
            raise ValueError('Invalid or duplicate build input name')
        if not re.fullmatch(r'[a-f0-9]{64}',checksum) or not item.get('source_url'):
            raise ValueError('Build input requires a source and SHA256')
        path=Path(item['path'])
        if not path.is_file() or digest(path)!=checksum:raise ValueError('Pinned build input changed')
        inputs[name]=path
        mounts.append('--mount=type=bind,source=build-input-'+name+',target=/opt/biopack-build-inputs/'+name)
        receipts.append({'name':name,'sha256':checksum,'source_url':item['source_url']})
    config={'name':s['package'],'version':s['selected_version'],'commit':s['commit'],'files':s['code_manifest']['files'],
        'build_commands':spec['commands'],'probes':spec['probes'],'python_modules':modules,'build_inputs':receipts}
    lines=[f'FROM {base}','USER root','WORKDIR /opt/biopack-install','COPY source.json build.py probe.py requirements.txt ./']
    if apt:lines+=['RUN apt-get update && apt-get install -y --no-install-recommends '+' '.join(apt)+' && rm -rf /var/lib/apt/lists/*']
    if deps:lines+=['RUN python -m pip install --no-cache-dir -r requirements.txt && python -m pip check']
    lines+=['RUN --mount=type=bind,source=code.tar.gz,target=/opt/biopack-install/code.tar.gz mkdir -p /opt/biopack-method && tar -xzf code.tar.gz -C /opt/biopack-method',
        'RUN '+(' '.join(mounts)+' ' if mounts else '')+'python build.py','ENV HOME=/tmp PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 PYTHONPATH=/opt/biopack-method PATH=/opt/biopack-method/bin:$PATH',
        'WORKDIR /work','USER 65532:65532','ENTRYPOINT []','CMD ["python"]','']
    return {**{'build-input-'+name:path for name,path in inputs.items()},'Dockerfile':'\n'.join(lines),'code.tar.gz':archive,'source.json':json.dumps(config),'build.py':BUILD,
        'probe.py':PROBE,'requirements.txt':'\n'.join(deps)+'\n'}
