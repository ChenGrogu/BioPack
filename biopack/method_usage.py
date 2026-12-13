"""Version-bound documentation retrieval and native usage plans for existing images.

The controller never imports scientific packages or executes generated scripts.
Only the fixed documentation reader runs when preparing an answer.
"""
import hashlib
import json
from pathlib import Path
import re
import shlex

from biopack import process
from biopack.common import require, read_json, write_json, sha256

# Runs inside the selected image, without mounts, credentials or network.
DOC_READER = r'''
import ast, importlib.metadata as md, json, pathlib, subprocess, sys, re
query=json.loads(sys.argv[1]); records=[]; versions={}; errors=[]
for name in query['python']:
 try:
  dist=md.distribution(name); versions[name]=dist.version
  for rel in dist.files or []:
   if str(rel).endswith('.py') and '..' not in pathlib.PurePosixPath(str(rel)).parts:
    path=pathlib.Path(dist.locate_file(rel))
    try: tree=ast.parse(path.read_text(encoding='utf-8'))
    except (OSError,SyntaxError,UnicodeError): continue
    module=str(rel).removesuffix('.py').replace('/','.').removesuffix('.__init__')
    for node in ast.walk(tree):
     if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and not node.name.startswith('_'):
      doc=ast.get_docstring(node)
      if doc:
       signature=node.name+'('+ast.unparse(node.args)+')' if hasattr(node,'args') else node.name
       records.append({'package':name,'version':dist.version,'entrypoint':module+'.'+node.name,'location':str(rel)+':'+str(node.lineno),'text':signature+'\n'+doc})
  executables={}
  for rel in dist.files or []:
   path=pathlib.Path(dist.locate_file(rel)).resolve()
   if path.parent==pathlib.Path(sys.executable).parent and path.is_file() and not path.name.startswith('.'):
    executables[path.name]=str(path)
  for ep in dist.entry_points:
   if ep.group=='console_scripts':
    executables[ep.name]=str(pathlib.Path(sys.executable).parent/ep.name)
  for entry,executable in executables.items():
   try:
    help_result=subprocess.run([executable,'--help'],capture_output=True,text=True,timeout=30)
    help_text=help_result.stdout+'\n'+help_result.stderr
    if help_text.strip():records.append({'package':name,'version':dist.version,'entrypoint':entry,'location':'installed distribution CLI help','text':help_text,'executable':executable})
   except Exception:pass
 except Exception as exc: errors.append({'package':name,'error':type(exc).__name__})
for name in query['r']:
 code='p <- commandArgs(TRUE)[1]; cat("BIOPACK_VERSION:", as.character(packageVersion(p)), "\n", sep=""); d <- tools::Rd_db(p); for(n in names(d)){ cat("\nBIOPACK_TOPIC:",n,"\n",sep=""); cat(paste(capture.output(tools::Rd2txt(d[[n]])),collapse="\n")); }'
 try:
  p=subprocess.run(['Rscript','--vanilla','-e',code,name],capture_output=True,text=True,check=True)
  version=p.stdout.split('BIOPACK_VERSION:',1)[1].splitlines()[0].strip(); versions[name]=version
  for topic in p.stdout.split('\nBIOPACK_TOPIC:')[1:]:
   title,_,body=topic.partition('\n');records.append({'package':name,'version':version,'entrypoint':title.removesuffix('.Rd'),'location':'R help/'+title,'text':body})
 except Exception as exc: errors.append({'package':name,'error':type(exc).__name__})
for name, executable in query.get('system',{}).items():
 try:
  p=subprocess.run([executable,'-h'],capture_output=True,text=True,timeout=30)
  text=p.stdout+'\n'+p.stderr
  if not text.strip():raise ValueError('No CLI documentation')
  probe=subprocess.run([executable,'-v'],capture_output=True,text=True,timeout=30)
  expected=query['expected_system'][name]
  if not re.search(r'(?<![0-9.])'+re.escape(expected)+r'(?![0-9.])',probe.stdout+'\n'+probe.stderr+'\n'+text):raise ValueError('CLI version not confirmed')
  versions[name]=expected
  records.append({'package':name,'version':versions[name],'entrypoint':executable,'executable':executable,'location':'installed CLI help','text':text})
 except Exception as exc:errors.append({'package':name,'error':type(exc).__name__})
print(json.dumps({'records':records,'versions':versions,'errors':errors}))
'''

ENV_READER = r'''
import glob,json,pathlib,subprocess,sys
roots=[sys.executable]+glob.glob('/opt/*/bin/python')+glob.glob('/opt/*/*/bin/python')
probe="import importlib.metadata as m,json,sys;print(json.dumps({'python_executable':sys.executable,'python_packages':{d.metadata['Name']:d.version for d in m.distributions() if d.metadata['Name']}}))"
rows=[]
for executable in dict.fromkeys(roots):
 try:
  result=subprocess.run([executable,'-c',probe],capture_output=True,text=True,timeout=20,check=True);rows.append(json.loads(result.stdout))
 except Exception:pass
print(json.dumps(rows))
'''


def method_packages(bundle, identity):
    """Select the method's measured packages, not every dependency in the image."""
    inventory = bundle.get('software_inventory') or {}
    normalize = lambda x: re.sub(r'[^a-z0-9]', '', x.lower())
    source = bundle['tool'].get('source', {})
    tool = bundle['tool']; original = tool.get('original_package') or {}
    hint = {normalize(identity.rstrip('/').split('/')[-1]), normalize(tool.get('package','')),
            normalize(original.get('name',''))}
    hint.update(normalize(x) for x in re.findall(r'\b([A-Za-z][A-Za-z0-9_-]*)(?:::|\.)',tool.get('original_entrypoint','')))
    aliases = {'scvi':'scvitools','tangram':'tangramsc'}
    hint.update(aliases[x] for x in list(hint) if x in aliases)
    selected = {'python': {}, 'r': {}, 'system': {}}
    for language, field in (('python','python_packages'), ('r','r_packages')):
        for name, version in inventory.get(field, {}).items():
            word = normalize(name)
            if word != 'biopack' and word in hint:
                selected[language][name] = str(version)
    if original.get('name') and not any(normalize(original['name']) in {normalize(k) for k in x} for x in selected.values()):
        language='system' if original.get('platform')=='native_CLI' else 'r' if original['name']+'::' in tool.get('original_entrypoint','') else 'python'
        selected[language][original['name']]=str(original['version'])
    require(any(selected.values()), 'E_USAGE_PACKAGE', 'No measured method package matches this image. Collect its software inventory first.')
    return selected


def documentation(bundle_path, identity, cache):
    bundle = read_json(bundle_path)
    require(re.fullmatch(r'sha256:[0-9a-f]{64}', bundle['image_id']), 'E_USAGE_IMAGE', 'Expected an immutable image ID')
    packages = method_packages(bundle, identity)
    key = hashlib.sha256(json.dumps([bundle['image_id'], packages, DOC_READER, ENV_READER], sort_keys=True).encode()).hexdigest()
    target = Path(cache) / (key + '.json')
    if target.is_file():
        record = read_json(target)
        require(record['image_id'] == bundle['image_id'] and record['packages'] == packages,
                'E_USAGE_CACHE', 'Documentation cache belongs to another image')
        require(record['records_sha256']==hashlib.sha256(json.dumps(record['records'],sort_keys=True).encode()).hexdigest(),
                'E_USAGE_CACHE','Documentation cache content changed')
        return record
    inspection=process.run(['docker','image','inspect',bundle['image_id']],capture_output=True,timeout=30)
    loaded=False
    if inspection.returncode:
        artifact=bundle.get('artifacts',{}).get('docker_archive',{})
        root=Path(bundle_path).resolve().parent
        archive=(root/artifact.get('path','image.docker.tar')).resolve()
        require(archive.is_relative_to(root) and archive.is_file() and sha256(archive)==artifact.get('sha256'),
                'E_USAGE_ARCHIVE','The registered Docker archive is absent or has changed')
        with archive.open('rb') as stream:
            restored=process.run(['docker','load'],stdin=stream,capture_output=True,timeout=600)
        require(restored.returncode==0,'E_USAGE_RUNTIME','Cannot load the checksum-verified image archive')
        verified=process.run(['docker','image','inspect',bundle['image_id']],capture_output=True,timeout=30)
        require(verified.returncode==0,'E_USAGE_IMAGE','Archive does not provide the recorded image ID')
        loaded=True
    executable = (bundle.get('software_inventory') or {}).get('python_executable') or 'python3'
    require(re.fullmatch(r'/[A-Za-z0-9_./-]+', executable) is not None or executable == 'python3',
            'E_USAGE_EXECUTABLE', 'Invalid recorded Python executable')
    prefix = ['docker','run','--rm','--network','none','--read-only','--user','65532:65532',
               '--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','64',
               '--tmpfs','/tmp:rw,nosuid,nodev,size=64m','--env','HOME=/tmp',
               '--env','OPENBLAS_NUM_THREADS=1','--env','OMP_NUM_THREADS=1']
    measured = dict(bundle.get('software_inventory') or {})
    if packages['python']:
        envs=process.run(prefix+['--entrypoint',executable,bundle['image_id'],'-c',ENV_READER],capture_output=True,text=True,encoding='utf-8',timeout=120)
        require(envs.returncode==0,'E_USAGE_RUNTIME','Cannot inspect Python environments in this image')
        normal=lambda s:re.sub(r'[-_.]+','-',s).lower()
        matches=[]
        for env in json.loads(envs.stdout):
            versions={normal(k):v for k,v in env['python_packages'].items()}
            if all(versions.get(normal(k))==v for k,v in packages['python'].items()):matches.append(env)
        require(matches,'E_USAGE_VERSION','No Python environment has the recorded method versions')
        chosen=next((e for e in matches if e['python_executable']==executable),matches[0])
        executable=chosen['python_executable'];measured.update(chosen)
    system={}
    if packages['system']:
        entry=shlex.split(bundle['tool'].get('original_entrypoint',''))[0]
        require(re.fullmatch(r'[A-Za-z0-9_.+-]+',entry),'E_USAGE_EXECUTABLE','Native CLI entrypoint must be explicit')
        system={name:entry for name in packages['system']}
    query={'python':list(packages['python']),'r':list(packages['r']), 'system':system,'expected_system':packages['system']}
    command=prefix+['--entrypoint',executable,bundle['image_id'],'-c',DOC_READER,json.dumps(query)]
    completed = process.run(command, capture_output=True, text=True, encoding='utf-8', timeout=180)
    require(completed.returncode == 0, 'E_USAGE_RUNTIME', 'Cannot read documentation from this image; load its Docker archive and check the configured runtime.')
    payload = json.loads(completed.stdout)
    for group in packages.values():
        for name, expected in group.items():
            require(payload['versions'].get(name) == expected, 'E_USAGE_VERSION', 'Installed package version differs from its image inventory: ' + name)
    records = []
    for item in payload['records']:
        # Split long manuals so retrieval does not truncate every later topic.
        for offset in range(0, len(item['text']), 6000):
            part = {**item, 'text': item['text'][offset:offset+6000], 'offset': offset}
            part['id'] = hashlib.sha256(json.dumps(part, sort_keys=True).encode()).hexdigest()
            records.append(part)
    require(records, 'E_USAGE_DOCUMENTATION', 'This image has no readable package documentation; attach the version-matched manual before generating commands.')
    record = {'image_id':bundle['image_id'], 'packages':packages, 'records':records, 'software_inventory':measured,
              'image_loaded_from_archive':loaded,'new_builds':0,
              'source':'Documentation read from installed package files in the immutable image',
              'reader_sha256':hashlib.sha256(DOC_READER.encode()).hexdigest(), 'errors':payload['errors']}
    record['records_sha256']=hashlib.sha256(json.dumps(records,sort_keys=True).encode()).hexdigest()
    target.parent.mkdir(parents=True, exist_ok=True)
    write_json(target, record)
    return record


def retrieve(document, query, limit=12):
    from sklearn.feature_extraction.text import HashingVectorizer
    from sklearn.metrics.pairwise import linear_kernel
    records = document['records']
    vectorizer = HashingVectorizer(analyzer='char', ngram_range=(3,5), n_features=2**18, alternate_sign=False)
    corpus = vectorizer.transform([r['entrypoint']+' '+r['text'] for r in records])
    scores = linear_kernel(vectorizer.transform([query]), corpus).ravel()
    order = sorted(range(len(records)), key=lambda i:float(scores[i]), reverse=True)[:limit]
    return [{**records[i], 'retrieval_score':float(scores[i])} for i in order]


def commands(bundle, answer, records, measured_inventory=None):
    """Render host commands ourselves. LLM output is only container script/argv."""
    if answer['status'] != 'ready':
        return None
    require(answer['citations'] and set(answer['citations']) <= {r['id'] for r in records},
            'E_USAGE_EVIDENCE', 'Answer must cite retrieved version-matched documentation')
    inventory = measured_inventory or bundle.get('software_inventory') or {}
    for dependency in answer['dependencies']:
        field = {'python':'python_packages','r':'r_packages','system':'system_packages'}[dependency['ecosystem']]
        installed = {re.sub(r'[-_.]+','-',k).lower():str(v) for k,v in inventory.get(field,{}).items()}
        version = installed.get(re.sub(r'[-_.]+','-',dependency['name']).lower())
        require(version and (not dependency['version'] or dependency['version']==version),
                'E_USAGE_DEPENDENCY', 'Required dependency is missing or has another version: '+dependency['name'])
    language = answer['language']
    script = answer['script']
    filename = 'analysis.py' if language == 'python' else 'analysis.R' if language == 'r' else None
    if language == 'python':
        import ast
        ast.parse(script)
        argv = [inventory.get('python_executable') or 'python3','/scripts/analysis.py']
    elif language == 'r':
        require(bool(script.strip()), 'E_USAGE_SCRIPT', 'R script is empty')
        argv = ['Rscript','--vanilla','/scripts/analysis.R']
    else:
        require(answer['argv'], 'E_USAGE_COMMAND', 'Native CLI arguments are missing')
        executables = {r['entrypoint']:r['executable'] for r in records if r.get('executable')}
        require(answer['argv'][0] in executables, 'E_USAGE_EXECUTABLE', 'CLI entrypoint was not found in this image documentation')
        argv = [executables[answer['argv'][0]], *answer['argv'][1:]]
    require(all(isinstance(v,str) and '\x00' not in v for v in argv), 'E_USAGE_COMMAND', 'Invalid argument')
    quote = shlex.quote
    setup = 'DATA=/absolute/data\nOUT=/absolute/new-results\nSCRIPTS=/absolute/scripts\nCPUS=4\nMEMORY=16g\nmkdir -p "$OUT"\n'
    mounts = '--mount "type=bind,src=$DATA,dst=/inputs,readonly" --mount "type=bind,src=$OUT,dst=/outputs"'
    if filename:
        mounts += ' --mount "type=bind,src=$SCRIPTS,dst=/scripts,readonly"'
    archive=bundle.get('artifacts',{}).get('docker_archive',{})
    restore=''
    if re.fullmatch(r'[0-9a-f]{64}',archive.get('sha256','')):
        restore='ARCHIVE=/absolute/method/image.docker.tar\ndocker image inspect '+quote(bundle['image_id'])+' >/dev/null 2>&1 || {\n  printf \'%s  %s\\n\' '+quote(archive['sha256'])+' "$ARCHIVE" | sha256sum --check - && docker load --input "$ARCHIVE"\n}\n'
    docker = setup + restore + ('docker run --rm --network none --read-only --user "$(id -u):$(id -g)" '
        '--cap-drop ALL --security-opt no-new-privileges --tmpfs /tmp:rw,nosuid,nodev '
        '--env HOME=/tmp --env MPLCONFIGDIR=/tmp --env OMP_NUM_THREADS="$CPUS" '
        '--cpus "$CPUS" --memory "$MEMORY" --workdir /outputs '+mounts+
        ' --entrypoint '+quote(argv[0])+' '+quote(bundle['image_id'])+' '+' '.join(map(quote,argv[1:])))
    bind = '--bind "$DATA:/inputs:ro" --bind "$OUT:/outputs:rw"'
    if filename:
        bind += ' --bind "$SCRIPTS:/scripts:ro"'
    sif = setup + 'SIF=/absolute/method/image.sif\nsingularity exec --containall --cleanenv --no-home --net --network none --pwd /outputs '+bind+' "$SIF" '+' '.join(map(quote,argv))
    slurm = '#!/usr/bin/env bash\n#SBATCH --cpus-per-task=4\n#SBATCH --mem=16G\nset -euo pipefail\n# Set site partition/account and load SingularityCE before submission.\n'+sif+'\n'
    return {'script_name':filename,'script':script if filename else '', 'docker':docker,
            'singularity':sif if bundle.get('artifacts',{}).get('sif',{}).get('status')=='passed' else None,
            'slurm':slurm if bundle.get('artifacts',{}).get('sif',{}).get('status')=='passed' else None,
            'image_id':bundle['image_id'], 'execution':'not_run', 'original_method_comparison':'not_run',
            'scope':'Native method usage; separate from the validated standard example. Linux command templates; edit paths and resources before running.'}
